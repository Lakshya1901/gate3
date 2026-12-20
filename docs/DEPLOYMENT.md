# AWS deployment

The Gate3 CDK stack defaults to `ap-south-1`. For an account created through
AWS Settings, use the Region AWS assigned to the project. Live AWS checks
require an AWS identity with deployment permission and a dedicated synthetic tenant.
Amplify Hosting serves the static browser build and needs no Git provider
connection. Hosted deployment is currently pending; see
[AWS preflight](SUBMISSION.md#aws-preflight) for the dated Mumbai errors and
the subsequent `NoCredentials` check on the local `.state/aws-cli` profile.

## Preflight

```sh
export GATE3_AWS_REGION=ap-south-1 # Set this to the project's assigned Region if different.
export AWS_DEFAULT_REGION="$GATE3_AWS_REGION"
aws sts get-caller-identity --region "$GATE3_AWS_REGION"
aws cloudformation list-stacks --region "$GATE3_AWS_REGION" --max-items 5
npm --prefix infra ci
npm --prefix infra run typecheck
npm --prefix infra run synth
npm --prefix frontend ci
uv sync --locked
docker build -f backend/Dockerfile -t gate3-lambda:local .
```

Confirm that the account can use Lambda images, ECR, Cognito Essentials,
Amplify Hosting, API Gateway HTTP APIs, DynamoDB, Secrets Manager, EventBridge,
CloudWatch and SNS in the selected region. Use a short-lived role or IAM Identity
Center profile in the authorized environment. The account must be isolated
from operational data. Deployment includes the usual CDK bootstrap and
CloudFormation role assumptions. For Docker behind a TLS proxy, set
`GATE3_DOCKER_CA` to the local CA bundle to pass it to CDK builds as a
BuildKit secret. [AWS regional services](https://aws.amazon.com/about-aws/global-infrastructure/regional-product-services/) · [CDK bootstrapping](https://docs.aws.amazon.com/cdk/v2/guide/bootstrapping.html)

For planning, allow a USD 5–15 monthly budget for a lightly used sandbox with
short log retention, on-demand DynamoDB, one standard secret, a minute-level
sweep, limited image storage and static Hosting. Review pricing for requests,
log ingestion, image storage, bandwidth and Cognito MAUs in your account.
Set an AWS Budget before provisioning. Charges depend on usage and free-tier
eligibility. [AWS Pricing Calculator](https://calculator.aws/) · [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/) · [Cognito pricing](https://aws.amazon.com/cognito/pricing/) · [Amplify pricing](https://aws.amazon.com/amplify/pricing/)

## Provision the isolated sandbox

Run these commands from the repository root. Use the verified account ID and
a unique Cognito prefix.

```sh
mkdir -p .state
(cd infra && npx cdk bootstrap "aws://ACCOUNT_ID/$GATE3_AWS_REGION")
(cd infra && npx cdk deploy Gate3 \
  --parameters CognitoDomainPrefix=YOUR_UNIQUE_PREFIX \
  --outputs-file ../.state/aws-outputs.json)
```

The stack puts the exact Amplify origin in the Cognito callback and API
Gateway CORS. Build the static site with the public identifiers from the
stack outputs. The export replaces the local build output in `frontend/.next`.
Use a separate checkout when a local production server is running.

```sh
GATE3_AMPLIFY_EXPORT=1 \
NEXT_PUBLIC_GATE3_API="$(jq -er '.Gate3.ApiOrigin' .state/aws-outputs.json)" \
NEXT_PUBLIC_GATE3_COGNITO_DOMAIN="$(jq -er '.Gate3.CognitoDomain' .state/aws-outputs.json)" \
NEXT_PUBLIC_GATE3_COGNITO_CLIENT="$(jq -er '.Gate3.UserPoolClientId' .state/aws-outputs.json)" \
  npm --prefix frontend run build
.venv/bin/python scripts/deploy_amplify.py --outputs .state/aws-outputs.json
```

The script validates the export, uploads the zip and waits for the Amplify job
result. Its AWS permissions are `amplify:CreateDeployment`,
`amplify:StartDeployment` and `amplify:GetJob` for this app and branch.
Amplify serves the public landing page. The shelter and operations API
requires scoped Cognito access tokens. [Amplify Hosting manual deployments](https://docs.aws.amazon.com/amplify/latest/userguide/manual-deploys.html)

Seed a synthetic tenant with the deployment profile.

```sh
PYTHONPATH=backend .venv/bin/python \
  scripts/provision_simulation.py --outputs .state/aws-outputs.json --tenant gate3-sandbox
```

In Cognito, create sandbox accounts and assign exactly one of the
`volunteer`, `caretaker` or `dispatcher` groups. Set the admin-managed
`custom:tenant` attribute to `gate3-sandbox`. For the caretaker, set
`custom:shelter` to the assigned synthetic shelter ID (`lotus`, `cedar`,
`peepal` or `birch`). The access-token trigger exposes these scopes to the API.
Browser sign-in uses Cognito Managed Login with authorization code and PKCE.
The deployed app labels the data Simulation and the environment AWS. The
deployed API disables open demo sessions and disposable local test routes.

## Verify the deployment

1. Run the Hosting and Gateway smoke check below.
2. Use a fresh browser and separate scoped Cognito sessions to place, confirm
   and check in a synthetic group. Check the callback and return to the workflow.
3. For a full API handoff check, supply a volunteer and assigned Lotus caretaker
   access token through untracked local credential files. Use freshly seeded
   inventory and pause other demo activity while the check runs.
4. Trace a request through the CloudWatch log group in the `GatewayLogs` output.
   Check Lambda's CloudWatch metrics, audit stream delivery and a scheduled
   EventBridge invocation of the Expiry function.
5. Measure the last-place race and lost-response replay separately on the live
   deployment before reporting live contention numbers.

```sh
.venv/bin/python scripts/verify_aws.py --outputs .state/aws-outputs.json
.venv/bin/python scripts/verify_aws.py --outputs .state/aws-outputs.json \
  --volunteer-token .state/volunteer.token --caretaker-token .state/caretaker.token
```

The API smoke check exercises role and shelter access, hold, retry,
confirmation, check-in, checkout and restored capacity. It releases the hold
or checks the group out when it can reach the API after a failed check.

## Teardown

Stop test traffic, record required synthetic results and run
`(cd infra && npx cdk destroy Gate3)` to remove the stack and its Amplify app.
Review the specific table names and User Pool ID in the outputs. The stack
retains these resources so the account owner can verify their contents before
deleting them. Review Secrets Manager, ECR assets and CloudWatch logs for
remaining costs. Shared CDK bootstrap resources may support other stacks.
