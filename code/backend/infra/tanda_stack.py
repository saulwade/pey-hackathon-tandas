"""Stack CDK (Python): DynamoDB + 3 Lambdas (Python) + API Gateway + EventBridge + Secrets Manager
+ alarmas CloudWatch (SNS opcional) + front estático opcional en S3/CloudFront (OAC).

Cumple el requisito de las bounties: AWS CDK + Lambda/API Gateway en Python + DynamoDB.
El código de las Lambdas se empaqueta desde ../ (tanda_core + orders_core + handlers); solo usa stdlib + boto3.

Contexto (`cdk synth -c clave=valor`), todo opcional:
  account / region         cuenta y región destino (por defecto: la del perfil; región us-east-1)
  max_amount               tope por cobro en MXN (PEY_MAX_AMOUNT_MXN, por defecto 5000)
  api_key_account_clabes   CLABEs (coma) ya ACTIVAS y conectadas a la API key en portal.pey.mx; no se re-registran
  alarm_email              crea un SNS topic y suscribe este correo a las alarmas
  web=true                 publica code/web en S3 privado + CloudFront (HTTPS) con OAC
  reserved_concurrency=N   concurrencia reservada para API y webhook (cuentas nuevas tienen límite 10: no usar ahí)
  legacy_scan=true         vuelve a permitir dynamodb:Scan (ya no hace falta: repo.py consulta GSI1)
  waf=false                no crea el WAF (por defecto sí: límite por IP sobre la API, ~6 USD/mes; hallazgo G-8)
  waf_ip_limit=N           peticiones por IP en 5 min antes de bloquear (por defecto 1000; CGNAT comparte IPs)
  shopify=true             bounty Shopify: Lambda ShopifyFn + rutas /shopify/* + secreto SEPARADO ShopifySecrets
                           (SHOPIFY_CLIENT_ID, SHOPIFY_CLIENT_SECRET, SHOPIFY_ADMIN_TOKEN opcional); ver code/bounty-shopify
  shopify_shop=X           dominio <tienda>.myshopify.com (sin él, /shopify/* responde 503 not_configured)
  shopify_gateway=X        subcadena del nombre del método de pago manual (por defecto "codi")
"""
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_cloudfront as cf
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_cloudwatch as cw
from aws_cdk import aws_cloudwatch_actions as cw_actions
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_secretsmanager as sm
from aws_cdk import aws_sns as sns
from aws_cdk import aws_sns_subscriptions as subs
from aws_cdk import aws_wafv2 as waf
from constructs import Construct

BACKEND = Path(__file__).resolve().parent.parent
WEB_DIR = BACKEND.parent / "web"
# Enlace de la tienda demo de WordPress Playground (~12 000 caracteres, lleva el token público de `demo-playground`).
# Vive solo en disco (ignorado por git); si existe al desplegar se publica un atajo corto en /tienda.html.
TIENDA_URL_FILE = BACKEND.parent / "bounty-woocommerce" / "playground" / "tienda-demo-url.local.txt"


def tienda_redirect_html(url: str) -> str:
    """Página mínima que redirige a la tienda de Playground (meta refresh: compatible con la CSP sin scripts)."""
    import html as _html
    if not url.startswith("https://playground.wordpress.net/"):
        raise ValueError("enlace de tienda inesperado")
    u = _html.escape(url, quote=True)
    return ('<!doctype html><html lang="es-MX"><head><meta charset="utf-8"><title>Tienda demo · Pey CoDi</title>'
            f'<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0;url={u}"></head>'
            f'<body><p>Abriendo la tienda demo de WooCommerce con CoDi… <a href="{u}">Ábrela aquí</a> (tarda ~20 s).</p>'
            '</body></html>')
# Lo que NO va en el zip de las Lambdas (solo deben ir tanda_core/, orders_core/ y handlers/).
EXCLUDE = [
    "infra", "tests", "scripts", "web", "docs", "node_modules", "cdk.out", ".venv", "venv",
    "__pycache__", "*.pyc", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".env", ".env.*", "*.md", "requirements*.txt", "pytest.ini", ".DS_Store", ".git", ".claude",
]
STAGE = "prod"
WEBHOOK_PATH = "/webhooks/pey"
SHOPIFY_WEBHOOK_PATH = "/shopify/webhooks"
SHOPIFY_SECRET_KEYS = ("SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET", "SHOPIFY_ADMIN_TOKEN")

# Acciones DynamoDB mínimas que usa DynamoRepo (get/put condicional/update/query). Sin comodines.
DDB_READ = ["dynamodb:GetItem", "dynamodb:BatchGetItem", "dynamodb:Query", "dynamodb:ConditionCheckItem"]
DDB_WRITE = ["dynamodb:PutItem", "dynamodb:UpdateItem"]


def _ctx_bool(node, key: str, default: bool) -> bool:
    v = node.try_get_context(key)
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "si", "sí")


class TandaStack(cdk.Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)
        ctx = self.node.try_get_context

        # ------------------------------------------------------------------ datos
        table = ddb.Table(
            self, "Table",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",  # rate limiting / ítems efímeros (agente B)
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(point_in_time_recovery_enabled=True),
            removal_policy=cdk.RemovalPolicy.RETAIN,  # el libro de pagos NO se borra con `cdk destroy`
        )
        # GSI1 (docs/CONTRACTS.md): tandas por estado -> gsi1pk="TANDA_STATUS#<status>", gsi1sk="<created>#<id>"
        table.add_global_secondary_index(
            index_name="GSI1",
            partition_key=ddb.Attribute(name="gsi1pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="gsi1sk", type=ddb.AttributeType.STRING),
            projection_type=ddb.ProjectionType.ALL,
        )

        # Contiene PEY_API_KEY, PEY_WEBHOOK_SECRET y APP_SECRET (JSON). Se llena a mano tras el deploy
        # (scripts/deploy.sh o docs/06). "CAMBIAR" es un marcador, no un secreto.
        secret = sm.Secret(
            self, "AppSecrets", description="Tanda Clara: PEY_API_KEY, PEY_WEBHOOK_SECRET, APP_SECRET",
            secret_object_value={k: cdk.SecretValue.unsafe_plain_text("CAMBIAR") for k in ("PEY_API_KEY", "PEY_WEBHOOK_SECRET", "APP_SECRET")},
        )

        # ---------------------------------------------------------------- Lambdas
        code = _lambda.Code.from_asset(str(BACKEND), exclude=EXCLUDE)
        env = {"TABLE_NAME": table.table_name, "PEY_SECRET_ARN": secret.secret_arn,
               "PEY_MAX_AMOUNT_MXN": str(ctx("max_amount") or "5000"),
               "API_KEY_ACCOUNT_CLABES": str(ctx("api_key_account_clabes") or "")}
        reserved = ctx("reserved_concurrency")
        reserved = int(reserved) if reserved not in (None, "", "0") else None

        def make_fn(cid: str, handler: str, desc: str, *, timeout: int = 25, reserve: bool = True,
                    extra_env: dict | None = None) -> _lambda.Function:
            log_group = logs.LogGroup(self, f"{cid}Logs", retention=logs.RetentionDays.TWO_WEEKS,
                                      removal_policy=cdk.RemovalPolicy.DESTROY)
            fn = _lambda.Function(
                self, cid, description=desc, handler=handler, code=code,
                runtime=_lambda.Runtime.PYTHON_3_12, architecture=_lambda.Architecture.ARM_64,
                timeout=cdk.Duration.seconds(timeout), memory_size=256, environment={**env, **(extra_env or {})},
                log_group=log_group, reserved_concurrent_executions=reserved if reserve else None,
            )
            # Para `aws logs tail` y para forzar arranque en frío tras rotar secretos (docs/06)
            cdk.CfnOutput(self, f"{cid}Name", value=fn.function_name)
            cdk.CfnOutput(self, f"{cid}LogGroup", value=log_group.log_group_name)
            return fn

        api_fn = make_fn("ApiFn", "handlers.api.lambda_handler", "Tanda Clara: API HTTP")
        hook_fn = make_fn("WebhookFn", "handlers.webhook.lambda_handler", "Tanda Clara: webhooks de Pey")
        rem_fn = make_fn("RemindersFn", "handlers.reminders.lambda_handler",
                         "Tanda Clara: recordatorios, sondeo de CLABEs y conciliación", timeout=120, reserve=False)

        # ------------------------------------------- bounty Shopify (opcional)
        shopify = _ctx_bool(self.node, "shopify", False)
        shop_fn = shop_secret = None
        if shopify:
            shop = str(ctx("shopify_shop") or "").strip().lower()
            if not shop:
                cdk.Annotations.of(self).add_warning(
                    "shopify=true sin -c shopify_shop=<tienda>.myshopify.com: /shopify/* responderá 503 not_configured")
            # Secreto SEPARADO del de Pey (se puede ceder/rotar sin tocar Pey). "CAMBIAR" es un marcador.
            shop_secret = sm.Secret(
                self, "ShopifySecrets", description="Tanda Clara · Shopify: SHOPIFY_CLIENT_ID, SHOPIFY_CLIENT_SECRET, SHOPIFY_ADMIN_TOKEN",
                secret_object_value={k: cdk.SecretValue.unsafe_plain_text("CAMBIAR") for k in SHOPIFY_SECRET_KEYS},
            )
            shop_env = {"SHOPIFY_SHOP": shop, "SHOPIFY_SECRET_ARN": shop_secret.secret_arn,
                        "SHOPIFY_GATEWAY_MATCH": str(ctx("shopify_gateway") or "codi"),
                        "SHOPIFY_API_VERSION": str(ctx("shopify_api_version") or "2026-10")}
            shop_fn = make_fn("ShopifyFn", "handlers.shopify_api.lambda_handler",
                              "Tanda Clara: Shopify (webhooks de pedidos, QR para el cliente, conciliación)",
                              extra_env=shop_env)
            for k, v in shop_env.items():  # el webhook de Pey marca pagado en Shopify
                hook_fn.add_environment(k, v)

        # ------------------------------------------------- IAM de mínimo privilegio
        table_arns = [table.table_arn, f"{table.table_arn}/index/*"]
        legacy_scan = _ctx_bool(self.node, "legacy_scan", False)
        fns_iam = [(api_fn, False), (hook_fn, legacy_scan), (rem_fn, legacy_scan)] + ([(shop_fn, False)] if shop_fn else [])
        for fn, scan in fns_iam:
            fn.add_to_role_policy(iam.PolicyStatement(sid="TablaLecturaEscritura", actions=DDB_READ + DDB_WRITE,
                                                      resources=table_arns))
            if scan:
                # Solo con -c legacy_scan=true (repo.py ya no hace Scan).
                fn.add_to_role_policy(iam.PolicyStatement(sid="TablaScanTransitorio", actions=["dynamodb:Scan"],
                                                          resources=[table.table_arn]))
            secret.grant_read(fn)  # GetSecretValue + DescribeSecret solo sobre este secreto
        if shop_secret is not None:  # solo las dos Lambdas que hablan con Shopify leen su secreto
            shop_secret.grant_read(shop_fn)
            shop_secret.grant_read(hook_fn)

        # ------------------------------------------------------------ API Gateway
        rest = apigw.RestApi(
            self, "Api", rest_api_name="tanda-clara",
            deploy_options=apigw.StageOptions(
                stage_name=STAGE, throttling_rate_limit=20, throttling_burst_limit=40,
                # métricas por método solo para el webhook (alarma de webhooks fallidos)
                method_options={f"{WEBHOOK_PATH}/POST": apigw.MethodDeploymentOptions(metrics_enabled=True)},
            ),
            default_cors_preflight_options=apigw.CorsOptions(allow_origins=apigw.Cors.ALL_ORIGINS, allow_methods=apigw.Cors.ALL_METHODS,
                                                              allow_headers=["content-type", "x-member-token", "x-member-id",
                                                                             "x-store-id", "x-store-token"]),
            binary_media_types=[],
            cloud_watch_role=False,
        )
        # /webhooks/pey -> Lambda de webhooks (cuerpo CRUDO; la firma se verifica ahí)
        rest.root.add_resource("webhooks").add_resource("pey").add_method("POST", apigw.LambdaIntegration(hook_fn))
        # todo lo demás -> API
        rest.root.add_proxy(default_integration=apigw.LambdaIntegration(api_fn), any_method=True)
        if shop_fn is not None:
            # /shopify/* -> ShopifyFn (más específico que el proxy raíz). CORS con Authorization (session token de
            # las extensiones de Shopify, que corren en un Web Worker con origen nulo: Shopify exige "*").
            rest.root.add_resource("shopify", default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS, allow_methods=["GET", "POST", "OPTIONS"],
                allow_headers=["authorization", "content-type", "x-store-id", "x-store-token"],
            )).add_proxy(default_integration=apigw.LambdaIntegration(shop_fn), any_method=True)

        # ------------------------------------------------- WAF: límite por IP (G-8)
        # El throttle del stage (20 rps) es compartido: sin esto, un solo cliente podía agotar el API para todos.
        if _ctx_bool(self.node, "waf", True):
            ip_limit = int(ctx("waf_ip_limit") or 1000)
            W = waf.CfnWebACL
            def ends_with(p: str):
                return W.StatementProperty(byte_match_statement=W.ByteMatchStatementProperty(
                    field_to_match=W.FieldToMatchProperty(uri_path={}), positional_constraint="ENDS_WITH",
                    search_string=p, text_transformations=[W.TextTransformationProperty(priority=0, type="NONE")]))
            es_webhook = ends_with(WEBHOOK_PATH)
            if shop_fn is not None:  # los webhooks de Shopify (firmados con HMAC) tampoco se limitan por IP
                es_webhook = W.StatementProperty(or_statement=W.OrStatementProperty(
                    statements=[ends_with(WEBHOOK_PATH), ends_with(SHOPIFY_WEBHOOK_PATH)]))
            # el webhook de Pey no se limita aquí (lo protege la firma; Pey reintenta)
            por_ip = W.RateBasedStatementProperty(
                limit=ip_limit, aggregate_key_type="IP", evaluation_window_sec=300,
                scope_down_statement=W.StatementProperty(not_statement=W.NotStatementProperty(statement=es_webhook)))
            regla = W.RuleProperty(
                name="LimitePorIp", priority=0, action=W.RuleActionProperty(block={}),
                statement=W.StatementProperty(rate_based_statement=por_ip),
                visibility_config=W.VisibilityConfigProperty(cloud_watch_metrics_enabled=True,
                                                             metric_name="tandaClaraLimitePorIp",
                                                             sampled_requests_enabled=False))
            acl = W(self, "ApiWaf", scope="REGIONAL", default_action=W.DefaultActionProperty(allow={}), rules=[regla],
                    visibility_config=W.VisibilityConfigProperty(cloud_watch_metrics_enabled=True,
                                                                 metric_name="tandaClaraWaf", sampled_requests_enabled=False))
            waf.CfnWebACLAssociation(self, "ApiWafAssoc", web_acl_arn=acl.attr_arn,
                                     resource_arn=rest.deployment_stage.stage_arn)

        # ----------------------------------------------------------- programación
        events.Rule(self, "Hourly", description="Tanda Clara: recordatorios y conciliación cada hora",
                    schedule=events.Schedule.rate(cdk.Duration.hours(1)),
                    targets=[targets.LambdaFunction(rem_fn, retry_attempts=2, max_event_age=cdk.Duration.hours(1))])

        # ---------------------------------------------------------------- alarmas
        topic = None
        alarm_email = ctx("alarm_email")
        if alarm_email:
            topic = sns.Topic(self, "AlarmTopic", display_name="Tanda Clara alarmas", enforce_ssl=True)
            topic.add_subscription(subs.EmailSubscription(str(alarm_email)))
        five_min = cdk.Duration.minutes(5)

        def alarm(cid: str, metric: cw.IMetric, desc: str, threshold: float = 1, periods: int = 1) -> cw.Alarm:
            a = cw.Alarm(self, cid, metric=metric, threshold=threshold, evaluation_periods=periods,
                         comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                         treat_missing_data=cw.TreatMissingData.NOT_BREACHING, alarm_description=desc)
            if topic:
                a.add_alarm_action(cw_actions.SnsAction(topic))
                a.add_ok_action(cw_actions.SnsAction(topic))
            return a

        for name, fn in (("Api", api_fn), ("Webhook", hook_fn), ("Reminders", rem_fn)) + ((("Shopify", shop_fn),) if shop_fn else ()):
            alarm(f"{name}ErrorsAlarm", fn.metric_errors(period=five_min, statistic="Sum"),
                  f"Lambda {name}: excepciones no controladas (ver aws logs tail).")
            alarm(f"{name}ThrottlesAlarm", fn.metric_throttles(period=five_min, statistic="Sum"),
                  f"Lambda {name}: invocaciones estranguladas (límite de concurrencia).")
        alarm("Api5xxAlarm", rest.metric_server_error(period=five_min, statistic="Sum"),
              "API Gateway: respuestas 5xx (Lambda falló, timeout o Pey caído).", threshold=3)
        hook_dims = {"ApiName": "tanda-clara", "Stage": STAGE, "Resource": WEBHOOK_PATH, "Method": "POST"}
        alarm("WebhookFailedAlarm",
              cw.Metric(namespace="AWS/ApiGateway", metric_name="5XXError", dimensions_map=hook_dims,
                        period=five_min, statistic="Sum"),
              "Webhooks de Pey respondidos con 5xx: Pey reintentará; si persiste, conciliar (docs/06).")
        alarm("WebhookRejectedAlarm",
              cw.Metric(namespace="AWS/ApiGateway", metric_name="4XXError", dimensions_map=hook_dims,
                        period=cdk.Duration.minutes(15), statistic="Sum"),
              "Webhooks rechazados (401/400): ¿PEY_WEBHOOK_SECRET (whsec_) mal configurado?", threshold=3)

        if shop_fn is not None:
            # Evento de conciliación: CoDi cobró pero no se pudo marcar el pedido en Shopify (o requiere revisión).
            for lid, fn in (("Shop", shop_fn), ("Hook", hook_fn)):
                logs.MetricFilter(self, f"ShopifyMarkFailed{lid}", log_group=fn.log_group,
                                  metric_namespace="TandaClara", metric_name="ShopifyNeedsAttention",
                                  filter_pattern=logs.FilterPattern.any(
                                      logs.FilterPattern.string_value("$.event", "=", "shopify_mark_failed"),
                                      logs.FilterPattern.string_value("$.event", "=", "shopify_needs_review")),
                                  metric_value="1")
            alarm("ShopifyNeedsAttentionAlarm",
                  cw.Metric(namespace="TandaClara", metric_name="ShopifyNeedsAttention", period=five_min, statistic="Sum"),
                  "Pago CoDi confirmado que no se pudo marcar en Shopify: POST /shopify/reconcile (code/bounty-shopify).")

        # ------------------------------------------------- front estático opcional
        api_base = f"https://{rest.rest_api_id}.execute-api.{self.region}.{self.url_suffix}/{STAGE}"
        if _ctx_bool(self.node, "web", False):
            bucket = s3.Bucket(
                self, "WebBucket", block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                encryption=s3.BucketEncryption.S3_MANAGED, enforce_ssl=True,
                removal_policy=cdk.RemovalPolicy.DESTROY, auto_delete_objects=True,
            )
            # CSP como cabecera (G-13): connect-src solo a la propia distribución y al dominio exacto del API.
            # El <meta> de index.html sigue para desarrollo local; el navegador aplica ambas (la intersección).
            api_origin = f"https://{rest.rest_api_id}.execute-api.{self.region}.{self.url_suffix}"
            csp = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
                   f"connect-src 'self' {api_origin}; object-src 'none'; base-uri 'none'; form-action 'self'; "
                   "frame-ancestors 'none'; upgrade-insecure-requests")
            headers = cf.ResponseHeadersPolicy(
                self, "WebHeaders", comment="Tanda Clara: CSP + cabeceras de seguridad",
                security_headers_behavior=cf.ResponseSecurityHeadersBehavior(
                    content_security_policy=cf.ResponseHeadersContentSecurityPolicy(content_security_policy=csp, override=True),
                    content_type_options=cf.ResponseHeadersContentTypeOptions(override=True),
                    frame_options=cf.ResponseHeadersFrameOptions(frame_option=cf.HeadersFrameOption.DENY, override=True),
                    referrer_policy=cf.ResponseHeadersReferrerPolicy(
                        referrer_policy=cf.HeadersReferrerPolicy.NO_REFERRER, override=True),
                    strict_transport_security=cf.ResponseHeadersStrictTransportSecurity(
                        access_control_max_age=cdk.Duration.days(365), include_subdomains=True, override=True),
                ),
            )
            dist = cf.Distribution(
                self, "WebCdn", comment="Tanda Clara front", default_root_object="index.html",
                price_class=cf.PriceClass.PRICE_CLASS_100,
                default_behavior=cf.BehaviorOptions(
                    origin=origins.S3BucketOrigin.with_origin_access_control(bucket),
                    viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    cache_policy=cf.CachePolicy.CACHING_OPTIMIZED,
                    response_headers_policy=headers,
                ),
            )
            s3deploy.BucketDeployment(
                self, "WebDeploy", destination_bucket=bucket, distribution=dist, distribution_paths=["/*"],
                sources=[
                    s3deploy.Source.asset(str(WEB_DIR), exclude=["node_modules", ".DS_Store", "*.map", "dev", "dev/*"]),
                    # config.js con la URL real de la API (el front puede leer window.TANDA_CONFIG.apiBase)
                    s3deploy.Source.data("config.js", cdk.Fn.join("", ['window.TANDA_CONFIG = {"apiBase": "', api_base, '"};\n'])),
                ] + ([s3deploy.Source.data("tienda.html", tienda_redirect_html(TIENDA_URL_FILE.read_text().strip()))]
                     if TIENDA_URL_FILE.exists() else []),
                memory_limit=256,
                # sin esto el navegador cachea app.js/styles.css por heurística y muestra versiones viejas tras un deploy;
                # no-cache = siempre revalida con ETag (304 si no cambió), así que sigue siendo barato
                cache_control=[s3deploy.CacheControl.no_cache()],
            )
            cdk.CfnOutput(self, "WebUrl", value=f"https://{dist.distribution_domain_name}")

        cdk.CfnOutput(self, "ApiUrl", value=rest.url)
        cdk.CfnOutput(self, "ApiBase", value=api_base, description="Valor para API_BASE del front (sin / final)")
        cdk.CfnOutput(self, "WebhookUrl", value=f"{rest.url}webhooks/pey")
        cdk.CfnOutput(self, "SecretArn", value=secret.secret_arn)
        cdk.CfnOutput(self, "TableName", value=table.table_name)
        if topic:
            cdk.CfnOutput(self, "AlarmTopicArn", value=topic.topic_arn)
        if shop_fn is not None:
            cdk.CfnOutput(self, "ShopifySecretArn", value=shop_secret.secret_arn)
            cdk.CfnOutput(self, "ShopifyWebhookUrl", value=f"{rest.url}shopify/webhooks",
                          description="URL para [[webhooks.subscriptions]] en shopify.app.toml")
            cdk.CfnOutput(self, "ShopifyPaymentUrl", value=f"{rest.url}shopify/payment",
                          description="BACKEND_URL de la extensión (code/bounty-shopify/app/extensions/codi-qr)")
