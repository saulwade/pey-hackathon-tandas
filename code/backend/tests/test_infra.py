"""Síntesis del stack CDK (sin cuenta AWS). Se salta si aws_cdk no está instalado.

Se sintetiza una sola vez por variante (fixtures de módulo) para que la suite siga rápida.
"""
import json
import sys
from pathlib import Path

import pytest

cdk = pytest.importorskip("aws_cdk")
from aws_cdk.assertions import Match, Template  # noqa: E402

INFRA = Path(__file__).resolve().parent.parent / "infra"
sys.path.insert(0, str(INFRA))
from tanda_stack import TandaStack  # noqa: E402


def _synth(tmp_path_factory, name: str, context: dict) -> Template:
    app = cdk.App(outdir=str(tmp_path_factory.mktemp(name)), context=context)
    stack = TandaStack(app, "TandaClaraStack", env=cdk.Environment(region="us-east-1"))
    return Template.from_stack(stack)


@pytest.fixture(scope="module")
def tpl(tmp_path_factory) -> Template:
    """Variante por defecto (lo que corre `make synth`)."""
    return _synth(tmp_path_factory, "cdk-default", {})


@pytest.fixture(scope="module")
def tpl_full(tmp_path_factory) -> Template:
    """Variante completa: front estático + correo de alarmas + sin Scan."""
    return _synth(tmp_path_factory, "cdk-full", {"web": "true", "alarm_email": "alarmas@example.com", "legacy_scan": "false"})


def _of_type(t: Template, type_: str) -> dict:
    return t.find_resources(type_)


def _statements(t: Template):
    for lid, res in _of_type(t, "AWS::IAM::Policy").items():
        for st in res["Properties"]["PolicyDocument"]["Statement"]:
            yield lid, st


def _as_list(v):
    return v if isinstance(v, list) else [v]


# ---------------------------------------------------------------- DynamoDB
def test_tabla_con_gsi1_y_ttl(tpl):
    tpl.resource_count_is("AWS::DynamoDB::Table", 1)
    tpl.has_resource_properties("AWS::DynamoDB::Table", {
        "BillingMode": "PAY_PER_REQUEST",
        "KeySchema": [{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
        "TimeToLiveSpecification": {"AttributeName": "ttl", "Enabled": True},
        "AttributeDefinitions": Match.array_with([{"AttributeName": "gsi1pk", "AttributeType": "S"},
                                                  {"AttributeName": "gsi1sk", "AttributeType": "S"}]),
        "GlobalSecondaryIndexes": [{
            "IndexName": "GSI1",
            "KeySchema": [{"AttributeName": "gsi1pk", "KeyType": "HASH"}, {"AttributeName": "gsi1sk", "KeyType": "RANGE"}],
            "Projection": {"ProjectionType": "ALL"},
        }],
    })
    tpl.has_resource("AWS::DynamoDB::Table", {"DeletionPolicy": "Retain"})


# ----------------------------------------------------------------- Lambdas
def test_tres_lambdas_python312_con_handlers(tpl):
    fns = {r["Properties"]["Handler"]: r["Properties"] for r in _of_type(tpl, "AWS::Lambda::Function").values()}
    for h in ("handlers.api.lambda_handler", "handlers.webhook.lambda_handler", "handlers.reminders.lambda_handler"):
        assert h in fns, h
        assert fns[h]["Runtime"] == "python3.12"
        env = fns[h]["Environment"]["Variables"]
        assert {"TABLE_NAME", "PEY_SECRET_ARN", "PEY_MAX_AMOUNT_MXN"} <= set(env)
        # nunca un secreto en variables de entorno
        assert not {"PEY_API_KEY", "PEY_WEBHOOK_SECRET", "APP_SECRET"} & set(env)
        assert "LoggingConfig" in fns[h]  # log group explícito


def test_log_retention_explicita(tpl):
    groups = _of_type(tpl, "AWS::Logs::LogGroup")
    assert len(groups) == 3
    assert all(g["Properties"]["RetentionInDays"] == 14 for g in groups.values())


def test_asset_lambda_sin_tests_ni_infra():
    from tanda_stack import EXCLUDE
    for pat in ("tests", "infra", "scripts", "web", ".env", ".env.*", "cdk.out", ".venv", "__pycache__"):
        assert pat in EXCLUDE


# --------------------------------------------------------------- API / reglas
def test_ruta_webhook_y_proxy(tpl):
    resources = {r["Properties"]["PathPart"] for r in _of_type(tpl, "AWS::ApiGateway::Resource").values()}
    assert {"webhooks", "pey", "{proxy+}"} <= resources
    tpl.has_resource_properties("AWS::ApiGateway::Method", {"HttpMethod": "POST", "AuthorizationType": "NONE"})
    tpl.has_resource_properties("AWS::ApiGateway::Stage", {
        "StageName": "prod",
        "MethodSettings": Match.array_with([Match.object_like({"ResourcePath": "/~1webhooks~1pey", "HttpMethod": "POST",
                                                               "MetricsEnabled": True})]),
    })


def test_regla_horaria(tpl):
    tpl.has_resource_properties("AWS::Events::Rule", {"ScheduleExpression": "rate(1 hour)", "State": "ENABLED"})


def test_outputs(tpl, tpl_full):
    outs = set(tpl.find_outputs("*"))
    assert {"ApiUrl", "ApiBase", "WebhookUrl", "SecretArn", "TableName"} <= outs
    assert "WebUrl" not in outs and "AlarmTopicArn" not in outs
    assert {"WebUrl", "AlarmTopicArn"} <= set(tpl_full.find_outputs("*"))


# --------------------------------------------------------------------- IAM
ALLOWED_STAR_RESOURCE = {"cloudfront:GetInvalidation", "cloudfront:CreateInvalidation"}  # BucketDeployment de CDK


@pytest.mark.parametrize("which", ["tpl", "tpl_full"])
def test_iam_sin_comodines(which, request):
    t = request.getfixturevalue(which)
    for lid, st in _statements(t):
        actions = _as_list(st["Action"])
        assert "*" not in actions and not any(a.endswith(":*") for a in actions), (lid, actions)
        if "*" in _as_list(st.get("Resource")):
            assert set(actions) <= ALLOWED_STAR_RESOURCE, (lid, actions)


def _policy_for(t: Template, prefix: str) -> list:
    pols = [r for lid, r in _of_type(t, "AWS::IAM::Policy").items() if lid.startswith(prefix)]
    assert len(pols) == 1, prefix
    return pols[0]["Properties"]["PolicyDocument"]["Statement"]


def test_iam_minimo_privilegio_por_lambda(tpl, tpl_full):
    for prefix in ("ApiFn", "WebhookFn", "RemindersFn"):
        sts = _policy_for(tpl, prefix)
        actions = {a for s in sts for a in _as_list(s["Action"])}
        assert {"dynamodb:Query", "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"} <= actions
        assert {"secretsmanager:GetSecretValue"} <= actions
        # nada de borrar tablas/ítems ni escribir el secreto
        assert not {"dynamodb:DeleteItem", "dynamodb:DeleteTable", "secretsmanager:PutSecretValue"} & actions
        # el Query alcanza al índice GSI1
        ddb = next(s for s in sts if "dynamodb:Query" in _as_list(s["Action"]))
        assert "/index/*" in json.dumps(ddb["Resource"])
    assert "dynamodb:Scan" not in json.dumps(_policy_for(tpl, "ApiFn"))
    for prefix in ("ApiFn", "WebhookFn", "RemindersFn"):  # con legacy_scan=false nadie hace Scan
        assert "dynamodb:Scan" not in json.dumps(_policy_for(tpl_full, prefix))


# ------------------------------------------------------------------ alarmas
def test_alarmas(tpl, tpl_full):
    alarms = _of_type(tpl, "AWS::CloudWatch::Alarm")
    metrics = {(a["Properties"].get("Namespace"), a["Properties"].get("MetricName")) for a in alarms.values()}
    assert ("AWS/Lambda", "Errors") in metrics and ("AWS/Lambda", "Throttles") in metrics
    assert ("AWS/ApiGateway", "5XXError") in metrics and ("AWS/ApiGateway", "4XXError") in metrics
    assert len(alarms) == 9  # 3 Lambdas x (errores, throttles) + 5xx API + webhooks 5xx/4xx
    tpl.resource_count_is("AWS::SNS::Topic", 0)
    tpl_full.resource_count_is("AWS::SNS::Topic", 1)
    tpl_full.has_resource_properties("AWS::SNS::Subscription", {"Protocol": "email", "Endpoint": "alarmas@example.com"})
    assert all(a["Properties"].get("AlarmActions") for a in _of_type(tpl_full, "AWS::CloudWatch::Alarm").values())


# ---------------------------------------------------------------- front web
def test_web_opcional_s3_privado_cloudfront_oac(tpl, tpl_full):
    tpl.resource_count_is("AWS::CloudFront::Distribution", 0)
    tpl_full.resource_count_is("AWS::CloudFront::OriginAccessControl", 1)
    tpl_full.has_resource_properties("AWS::S3::Bucket", {
        "PublicAccessBlockConfiguration": {"BlockPublicAcls": True, "BlockPublicPolicy": True,
                                           "IgnorePublicAcls": True, "RestrictPublicBuckets": True},
    })
    tpl_full.has_resource_properties("AWS::CloudFront::Distribution", {"DistributionConfig": Match.object_like({
        "DefaultRootObject": "index.html",
        "DefaultCacheBehavior": Match.object_like({"ViewerProtocolPolicy": "redirect-to-https"}),
    })})


# ------------------------------------------------------- G-8: WAF por IP
def test_waf_limite_por_ip_asociado_al_stage(tpl, tmp_path_factory):
    tpl.resource_count_is("AWS::WAFv2::WebACL", 1)
    tpl.resource_count_is("AWS::WAFv2::WebACLAssociation", 1)
    acl = next(iter(_of_type(tpl, "AWS::WAFv2::WebACL").values()))["Properties"]
    assert acl["Scope"] == "REGIONAL" and "Allow" in acl["DefaultAction"]
    rule = acl["Rules"][0]
    assert "Block" in rule["Action"]
    rb = rule["Statement"]["RateBasedStatement"]
    assert rb["AggregateKeyType"] == "IP" and rb["Limit"] == 1000
    # el webhook de Pey queda fuera del límite
    assert rb["ScopeDownStatement"]["NotStatement"]["Statement"]["ByteMatchStatement"]["SearchString"] == "/webhooks/pey"
    sin_waf = _synth(tmp_path_factory, "cdk-nowaf", {"waf": "false"})
    sin_waf.resource_count_is("AWS::WAFv2::WebACL", 0)


# ------------------------------------------------ G-13: CSP como cabecera
def test_cloudfront_csp_cabecera_con_dominio_del_api(tpl_full):
    pols = _of_type(tpl_full, "AWS::CloudFront::ResponseHeadersPolicy")
    assert len(pols) == 1
    sec = next(iter(pols.values()))["Properties"]["ResponseHeadersPolicyConfig"]["SecurityHeadersConfig"]
    csp = json.dumps(sec["ContentSecurityPolicy"])
    assert "frame-ancestors 'none'" in csp and "execute-api" in csp
    assert "connect-src 'self' https:;" not in csp  # ya no "cualquier https"
    assert sec["FrameOptions"]["FrameOption"] == "DENY"
    assert sec["StrictTransportSecurity"]["AccessControlMaxAgeSec"] == 31536000


# ------------------------------------------------- bounty Shopify (-c shopify=true)
@pytest.fixture(scope="module")
def tpl_shop(tmp_path_factory) -> Template:
    return _synth(tmp_path_factory, "cdk-shopify", {"shopify": "true", "shopify_shop": "tienda-demo.myshopify.com"})


def test_shopify_apagado_por_defecto(tpl):
    fns = {r["Properties"]["Handler"] for r in _of_type(tpl, "AWS::Lambda::Function").values()}
    assert "handlers.shopify_api.lambda_handler" not in fns
    tpl.resource_count_is("AWS::SecretsManager::Secret", 1)
    assert "shopify" not in {r["Properties"]["PathPart"] for r in _of_type(tpl, "AWS::ApiGateway::Resource").values()}
    hook = next(r for r in _of_type(tpl, "AWS::Lambda::Function").values()
                if r["Properties"]["Handler"] == "handlers.webhook.lambda_handler")
    assert "SHOPIFY_SHOP" not in hook["Properties"]["Environment"]["Variables"]


def test_shopify_lambda_rutas_y_secreto_separado(tpl_shop):
    fns = {r["Properties"]["Handler"]: r["Properties"] for r in _of_type(tpl_shop, "AWS::Lambda::Function").values()}
    shop = fns["handlers.shopify_api.lambda_handler"]
    assert shop["Runtime"] == "python3.12"
    env = shop["Environment"]["Variables"]
    assert env["SHOPIFY_SHOP"] == "tienda-demo.myshopify.com" and "SHOPIFY_SECRET_ARN" in env
    assert env["SHOPIFY_API_VERSION"] == "2026-10" and env["SHOPIFY_GATEWAY_MATCH"] == "codi"
    for f in fns.values():  # nunca secretos en variables de entorno
        assert not {"SHOPIFY_CLIENT_SECRET", "SHOPIFY_ADMIN_TOKEN", "SHOPIFY_CLIENT_ID"} & set(f["Environment"]["Variables"])
    # el webhook de Pey conoce la tienda para marcar pagado
    assert "SHOPIFY_SECRET_ARN" in fns["handlers.webhook.lambda_handler"]["Environment"]["Variables"]
    tpl_shop.resource_count_is("AWS::SecretsManager::Secret", 2)
    parts = {r["Properties"]["PathPart"] for r in _of_type(tpl_shop, "AWS::ApiGateway::Resource").values()}
    assert {"shopify", "webhooks", "pey", "{proxy+}"} <= parts
    assert {"ShopifySecretArn", "ShopifyWebhookUrl", "ShopifyPaymentUrl"} <= set(tpl_shop.find_outputs("*"))


def test_shopify_iam_minimo(tpl_shop):
    for lid, st in _statements(tpl_shop):
        actions = _as_list(st["Action"])
        assert "*" not in actions and not any(a.endswith(":*") for a in actions), (lid, actions)
    acts = {a for s in _policy_for(tpl_shop, "ShopifyFn") for a in _as_list(s["Action"])}
    assert {"dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query", "secretsmanager:GetSecretValue"} <= acts
    assert not {"dynamodb:Scan", "dynamodb:DeleteItem", "secretsmanager:PutSecretValue"} & acts
    shop_secret = next(s for s in _of_type(tpl_shop, "AWS::SecretsManager::Secret") if s.startswith("ShopifySecrets"))

    def reads(prefix):
        return shop_secret in json.dumps(_policy_for(tpl_shop, prefix))
    assert reads("ShopifyFn") and reads("WebhookFn")
    assert not reads("ApiFn") and not reads("RemindersFn")  # solo quien habla con Shopify lee su secreto


def test_shopify_waf_excluye_webhooks_y_alarma_conciliacion(tpl_shop):
    acl = next(iter(_of_type(tpl_shop, "AWS::WAFv2::WebACL").values()))["Properties"]
    scope = acl["Rules"][0]["Statement"]["RateBasedStatement"]["ScopeDownStatement"]
    ors = scope["NotStatement"]["Statement"]["OrStatement"]["Statements"]
    assert {s["ByteMatchStatement"]["SearchString"] for s in ors} == {"/webhooks/pey", "/shopify/webhooks"}
    tpl_shop.resource_count_is("AWS::Logs::MetricFilter", 2)
    alarms = _of_type(tpl_shop, "AWS::CloudWatch::Alarm")
    assert any(a["Properties"].get("MetricName") == "ShopifyNeedsAttention" for a in alarms.values())
    assert len(alarms) == 9 + 2 + 1  # + errores/throttles de ShopifyFn + conciliación


def test_tienda_redirect_only_playground_and_escaped():
    import pytest as _pt
    from infra.tanda_stack import tienda_redirect_html
    page = tienda_redirect_html('https://playground.wordpress.net/#{"a":"<b>"}')
    assert 'url=https://playground.wordpress.net/#{&quot;a&quot;:&quot;&lt;b&gt;&quot;}' in page and "<script" not in page
    with _pt.raises(ValueError):
        tienda_redirect_html("https://evil.example/x")
