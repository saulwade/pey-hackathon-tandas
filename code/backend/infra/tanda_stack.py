"""Stack CDK (Python): DynamoDB + 3 Lambdas (Python) + API Gateway + EventBridge + Secrets Manager.

Cumple el requisito de las bounties: AWS CDK + Lambda/API Gateway en Python + DynamoDB.
El código de las Lambdas se empaqueta desde ../ (tanda_core + handlers); solo usa stdlib + boto3 (incluido en el runtime).
"""
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_secretsmanager as sm
from constructs import Construct

BACKEND = str(Path(__file__).resolve().parent.parent)
EXCLUDE = ["infra", "tests", "scripts", "__pycache__", "*.pyc", ".pytest_cache", ".venv", "cdk.out"]


class TandaStack(cdk.Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        table = ddb.Table(
            self, "Table",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(point_in_time_recovery_enabled=True),
            removal_policy=cdk.RemovalPolicy.RETAIN,
        )

        # Contiene PEY_API_KEY, PEY_WEBHOOK_SECRET y APP_SECRET (JSON). Se llena a mano tras el deploy (ver docs/06).
        secret = sm.Secret(
            self, "AppSecrets", description="Tanda Clara: PEY_API_KEY, PEY_WEBHOOK_SECRET, APP_SECRET",
            secret_object_value={k: cdk.SecretValue.unsafe_plain_text("CAMBIAR") for k in ("PEY_API_KEY", "PEY_WEBHOOK_SECRET", "APP_SECRET")},
        )

        common = dict(
            runtime=_lambda.Runtime.PYTHON_3_12,
            code=_lambda.Code.from_asset(BACKEND, exclude=EXCLUDE),
            timeout=cdk.Duration.seconds(25),
            memory_size=256,
            environment={"TABLE_NAME": table.table_name, "PEY_SECRET_ARN": secret.secret_arn,
                         "PEY_MAX_AMOUNT_MXN": self.node.try_get_context("max_amount") or "5000"},
        )
        api_fn = _lambda.Function(self, "ApiFn", handler="handlers.api.lambda_handler", **common)
        hook_fn = _lambda.Function(self, "WebhookFn", handler="handlers.webhook.lambda_handler", **common)
        rem_fn = _lambda.Function(self, "RemindersFn", handler="handlers.reminders.lambda_handler", **common)
        for fn in (api_fn, hook_fn, rem_fn):
            table.grant_read_write_data(fn)
            secret.grant_read(fn)

        rest = apigw.RestApi(
            self, "Api", rest_api_name="tanda-clara",
            deploy_options=apigw.StageOptions(stage_name="prod", throttling_rate_limit=20, throttling_burst_limit=40),
            default_cors_preflight_options=apigw.CorsOptions(allow_origins=apigw.Cors.ALL_ORIGINS, allow_methods=apigw.Cors.ALL_METHODS,
                                                              allow_headers=["content-type", "x-member-token", "x-member-id"]),
            binary_media_types=[],
        )
        # /webhooks/pey -> Lambda de webhooks (cuerpo CRUDO; la firma se verifica ahí)
        rest.root.add_resource("webhooks").add_resource("pey").add_method("POST", apigw.LambdaIntegration(hook_fn))
        # todo lo demás -> API
        rest.root.add_proxy(default_integration=apigw.LambdaIntegration(api_fn), any_method=True)

        events.Rule(self, "Hourly", schedule=events.Schedule.rate(cdk.Duration.hours(1)),
                    targets=[targets.LambdaFunction(rem_fn)])

        cdk.CfnOutput(self, "ApiUrl", value=rest.url)
        cdk.CfnOutput(self, "WebhookUrl", value=f"{rest.url}webhooks/pey")
        cdk.CfnOutput(self, "SecretArn", value=secret.secret_arn)
        cdk.CfnOutput(self, "TableName", value=table.table_name)
