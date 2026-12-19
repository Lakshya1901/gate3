import * as path from 'node:path'
import {
  App, CfnOutput, CfnParameter, DockerBuildSecret, Duration, RemovalPolicy, Stack,
  aws_amplify as amplify,
  aws_apigatewayv2 as apigw,
  aws_apigatewayv2_authorizers as authorizers,
  aws_apigatewayv2_integrations as integrations,
  aws_cognito as cognito,
  aws_dynamodb as dynamodb,
  aws_ecr_assets as ecrAssets,
  aws_events as events,
  aws_events_targets as targets,
  aws_iam as iam,
  aws_lambda as lambda,
  aws_lambda_event_sources as sources,
  aws_logs as logs,
  aws_secretsmanager as secrets,
  aws_sns as sns,
} from 'aws-cdk-lib'

const app = new App()
const stack = new Stack(app, 'Gate3', { env: {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.GATE3_AWS_REGION || 'ap-south-1',
} })
const web = new amplify.CfnApp(stack, 'Web', { name: 'gate3-web', platform: 'WEB' })
const webBranch = new amplify.CfnBranch(stack, 'WebBranch', {
  appId: web.attrAppId,
  branchName: 'demo',
  enableAutoBuild: false,
  stage: 'DEVELOPMENT',
})
const webOrigin = `https://demo.${web.attrDefaultDomain}`
const cognitoPrefix = new CfnParameter(stack, 'CognitoDomainPrefix', {
  type: 'String', allowedPattern: '[a-z0-9][a-z0-9-]{2,61}[a-z0-9]',
})

const keys = ['Shelters', 'Reservations', 'IdempotencyKeys', 'AuditEvents', 'CodeLookups'] as const
const tables = Object.fromEntries(keys.map(name => [name, new dynamodb.Table(stack, name, {
  partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
  billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
  encryption: dynamodb.TableEncryption.AWS_MANAGED,
  stream: name === 'AuditEvents' ? dynamodb.StreamViewType.NEW_IMAGE : undefined,
  timeToLiveAttribute: name === 'CodeLookups' || name === 'IdempotencyKeys' ? 'expires' : undefined,
  removalPolicy: RemovalPolicy.RETAIN,
})])) as Record<typeof keys[number], dynamodb.Table>
tables.Reservations.addGlobalSecondaryIndex({
  indexName: 'ByShelterTime',
  partitionKey: { name: 'gpk', type: dynamodb.AttributeType.STRING },
  sortKey: { name: 'gsk', type: dynamodb.AttributeType.STRING },
  projectionType: dynamodb.ProjectionType.KEYS_ONLY,
})

const pool = new cognito.UserPool(stack, 'Users', {
  selfSignUpEnabled: false,
  signInAliases: { username: true, email: true },
  customAttributes: {
    tenant: new cognito.StringAttribute({ minLen: 2, maxLen: 48, mutable: true }),
    shelter: new cognito.StringAttribute({ minLen: 1, maxLen: 48, mutable: true }),
  },
  featurePlan: cognito.FeaturePlan.ESSENTIALS,
  removalPolicy: RemovalPolicy.RETAIN,
})
const tokenClaims = new lambda.Function(stack, 'AccessClaims', {
  runtime: lambda.Runtime.NODEJS_22_X, handler: 'index.handler',
  code: lambda.Code.fromInline(`
exports.handler = async (event) => {
  const attributes = event.request.userAttributes;
  const claims = {};
  if (attributes['custom:tenant']) claims.gate3_tenant = attributes['custom:tenant'];
  if (attributes['custom:shelter']) claims.gate3_shelter = attributes['custom:shelter'];
  event.response = { claimsAndScopeOverrideDetails: {
    accessTokenGeneration: { claimsToAddOrOverride: claims }
  } };
  return event;
};`),
  logGroup: new logs.LogGroup(stack, 'ClaimsLogs', { retention: logs.RetentionDays.ONE_WEEK }),
})
pool.addTrigger(cognito.UserPoolOperation.PRE_TOKEN_GENERATION_CONFIG, tokenClaims, cognito.LambdaVersion.V2_0)
for (const role of ['volunteer', 'caretaker', 'dispatcher']) {
  new cognito.CfnUserPoolGroup(stack, `Role-${role}`, { groupName: role, userPoolId: pool.userPoolId })
}
const domain = pool.addDomain('Domain', { cognitoDomain: { domainPrefix: cognitoPrefix.valueAsString } })
const client = pool.addClient('WebClient', {
  generateSecret: false,
  oAuth: {
    flows: { authorizationCodeGrant: true },
    scopes: [cognito.OAuthScope.OPENID],
    callbackUrls: [`${webOrigin}/auth/callback`],
    logoutUrls: [webOrigin],
  },
  readAttributes: new cognito.ClientAttributes().withCustomAttributes('tenant', 'shelter'),
  writeAttributes: new cognito.ClientAttributes().withStandardAttributes({ fullname: true }),
  accessTokenValidity: Duration.minutes(30),
  enableTokenRevocation: true,
  preventUserExistenceErrors: true,
})
const issuer = `https://cognito-idp.${stack.region}.amazonaws.com/${pool.userPoolId}`
const secret = new secrets.Secret(stack, 'LedgerSecret', { generateSecretString: { passwordLength: 48 } })
const env = Object.fromEntries(keys.map(name => [`GATE3_${name.toUpperCase()}`, tables[name].tableName]))

function worker(id: string, handler: string, environment?: Record<string, string>) {
  const caBundle = process.env.GATE3_DOCKER_CA
  return new lambda.DockerImageFunction(stack, id, {
    architecture: lambda.Architecture.X86_64,
    code: lambda.DockerImageCode.fromImageAsset(path.join(__dirname, '..'), {
      file: 'backend/Dockerfile',
      cmd: [handler],
      platform: ecrAssets.Platform.LINUX_AMD64,
      buildSecrets: caBundle ? { proxy_ca: DockerBuildSecret.fromSrc(caBundle) } : undefined,
    }),
    environment, memorySize: 1024, timeout: Duration.seconds(28),
    logGroup: new logs.LogGroup(stack, `${id}Logs`, { retention: logs.RetentionDays.ONE_WEEK }),
  })
}
const alertsTopic = new sns.Topic(stack, 'ShelterAlerts', {
  displayName: 'Gate 3 Winter Shelter Alerts',
})
const ledgerEnv = { ...env, GATE3_SECRET_ARN: secret.secretArn }
const apiFn = worker('Handoff', 'gate3.aws.handler', { ...ledgerEnv, GATE3_ISSUER: issuer, GATE3_CLIENT_ID: client.userPoolClientId })
const expiry = worker('Expiry', 'gate3.aws.sweep', ledgerEnv)
const stream = worker('AuditDelivery', 'gate3.aws.audit_stream', {
  GATE3_ALERTS_TOPIC_ARN: alertsTopic.topicArn,
})
alertsTopic.grantPublish(stream)

for (const fn of [apiFn, expiry]) {
  fn.addToRolePolicy(new iam.PolicyStatement({
    actions: ['dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:PutItem', 'dynamodb:DeleteItem', 'dynamodb:ConditionCheckItem'],
    resources: Object.values(tables).map(table => table.tableArn),
  }))
  secret.grantRead(fn)
}
expiry.addToRolePolicy(new iam.PolicyStatement({ actions: ['dynamodb:Scan'], resources: [tables.Shelters.tableArn] }))
new events.Rule(stack, 'SweepSchedule', { schedule: events.Schedule.rate(Duration.minutes(1)), targets: [new targets.LambdaFunction(expiry)] })
stream.addEventSource(new sources.DynamoEventSource(tables.AuditEvents, {
  startingPosition: lambda.StartingPosition.TRIM_HORIZON, batchSize: 100, retryAttempts: 5,
  bisectBatchOnError: true,
}))

const api = new apigw.HttpApi(stack, 'Api', {
  defaultAuthorizer: new authorizers.HttpJwtAuthorizer('Gate3Jwt', issuer, { jwtAudience: [client.userPoolClientId] }),
  corsPreflight: {
    allowOrigins: [webOrigin],
    allowMethods: [apigw.CorsHttpMethod.GET, apigw.CorsHttpMethod.POST, apigw.CorsHttpMethod.OPTIONS],
    allowHeaders: ['Authorization', 'Content-Type', 'Idempotency-Key'],
    exposeHeaders: ['X-Idempotent-Replay'],
  },
})
api.addRoutes({
  path: '/api/{proxy+}', methods: [apigw.HttpMethod.GET, apigw.HttpMethod.POST],
  integration: new integrations.HttpLambdaIntegration('HandoffIntegration', apiFn),
})

const apiLogs = new logs.LogGroup(stack, 'GatewayAccessLogs', {
  retention: logs.RetentionDays.ONE_WEEK,
  removalPolicy: RemovalPolicy.DESTROY,
})
const stage = api.defaultStage?.node.defaultChild as apigw.CfnStage
stage.accessLogSettings = {
  destinationArn: apiLogs.logGroupArn,
  format: JSON.stringify({
    requestId: '$context.requestId',
    route: '$context.routeKey',
    status: '$context.status',
    latencyMs: '$context.responseLatency',
  }),
}

new CfnOutput(stack, 'AwsRegion', { value: stack.region })
new CfnOutput(stack, 'ApiOrigin', { value: api.apiEndpoint })
new CfnOutput(stack, 'UserPoolId', { value: pool.userPoolId })
new CfnOutput(stack, 'UserPoolClientId', { value: client.userPoolClientId })
new CfnOutput(stack, 'CognitoDomain', { value: domain.baseUrl() })
new CfnOutput(stack, 'AmplifyAppId', { value: web.attrAppId })
new CfnOutput(stack, 'AmplifyBranch', { value: webBranch.branchName })
new CfnOutput(stack, 'WebOrigin', { value: webOrigin })
new CfnOutput(stack, 'GatewayLogs', { value: apiLogs.logGroupName })
new CfnOutput(stack, 'AlertsTopicArn', { value: alertsTopic.topicArn })
for (const name of keys) new CfnOutput(stack, `Table${name}`, { value: tables[name].tableName })
