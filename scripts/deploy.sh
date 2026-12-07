#!/usr/bin/env bash
# Despliegue guiado de Tanda Clara (AWS CDK).  Uso:  bash scripts/deploy.sh   (o `make deploy-guided`)
#
# - Compatible con bash 3.2 (macOS) y Linux. No guarda secretos en archivos ni en el historial:
#   se leen con `read -s` y viajan por stdin (nunca como argumento de un comando).
# - Pasos: herramientas -> identidad AWS -> bootstrap -> pruebas -> cdk deploy -> Outputs -> secretos -> siguientes pasos.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/code/backend"
INFRA="$BACKEND/infra"
OUTPUTS="$INFRA/cdk.out/outputs.json"
STACK="TandaClaraStack"
CDK="npx -y aws-cdk@2"

bold() { printf '\033[1m%s\033[0m\n' "$*"; }
info() { printf '  %s\n' "$*"; }
warn() { printf '\033[33m! %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[31mx %s\033[0m\n' "$*" >&2; exit 1; }

# ask VAR "Pregunta" "default"  -> respuesta en la variable VAR (sin eval de la entrada)
ask() {
  local __var="$1" __q="$2" __def="${3:-}" __ans=""
  if [ -n "$__def" ]; then printf '%s [%s]: ' "$__q" "$__def"; else printf '%s: ' "$__q"; fi
  IFS= read -r __ans || true
  [ -z "$__ans" ] && __ans="$__def"
  printf -v "$__var" '%s' "$__ans"
}
# yes "Pregunta" "s|n" -> 0 si sí
yes_no() {
  local ans=""
  ask ans "$1 (s/n)" "${2:-n}"
  case "$ans" in s|S|si|SI|Si|sí|y|Y|yes) return 0 ;; *) return 1 ;; esac
}
# Lee un secreto sin eco. Resultado en la variable nombrada (nunca se imprime).
read_secret() {
  local __var="$1" __q="$2" __val=""
  printf '%s (Enter = dejar el actual): ' "$__q"
  IFS= read -rs __val || true
  printf '\n'
  printf -v "$__var" '%s' "$__val"
}

# ------------------------------------------------------------------ 1. herramientas
bold "1/7 Verificando herramientas"
for t in aws node npx python3; do
  command -v "$t" >/dev/null 2>&1 || die "Falta '$t'. Instálalo (aws: https://aws.amazon.com/cli/ · node 20+: https://nodejs.org)."
done
info "aws $(aws --version 2>&1 | cut -d' ' -f1) · node $(node -v) · $(python3 --version)"

PY="python3"
[ -x "$BACKEND/.venv/bin/python" ] && PY="$BACKEND/.venv/bin/python"
if ! "$PY" -c "import aws_cdk, constructs" >/dev/null 2>&1; then
  warn "No encuentro aws-cdk-lib en $PY."
  if yes_no "¿Creo code/backend/.venv e instalo requirements-dev.txt?" s; then
    python3 -m venv "$BACKEND/.venv"
    "$BACKEND/.venv/bin/pip" install -q -r "$BACKEND/requirements-dev.txt"
    PY="$BACKEND/.venv/bin/python"
  else
    die "Instala dependencias: cd code/backend && pip install -r requirements-dev.txt"
  fi
fi
info "Python para CDK: $PY"

# ------------------------------------------------------------------ 2. identidad
bold "2/7 Identidad AWS"
if ! IDENT="$(aws sts get-caller-identity --output json 2>/dev/null)"; then
  die "Sin credenciales válidas. Ejecuta 'aws configure' o 'aws sso login --profile <perfil>' y exporta AWS_PROFILE."
fi
ACCOUNT="$(printf '%s' "$IDENT" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["Account"])')"
ARN="$(printf '%s' "$IDENT" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["Arn"])')"
DEF_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region 2>/dev/null || true)}}"
ask REGION "Región" "${DEF_REGION:-us-east-1}"
info "Cuenta: $ACCOUNT"
info "Identidad: $ARN"
info "Región: $REGION"
yes_no "¿Es la cuenta correcta para desplegar?" n || die "Cancelado."
export AWS_REGION="$REGION" CDK_DEFAULT_ACCOUNT="$ACCOUNT" CDK_DEFAULT_REGION="$REGION"

# ------------------------------------------------------------------ 3. bootstrap
bold "3/7 Bootstrap de CDK"
if aws cloudformation describe-stacks --stack-name CDKToolkit --region "$REGION" >/dev/null 2>&1; then
  info "CDKToolkit ya existe en $REGION."
else
  warn "La cuenta/región no tiene bootstrap de CDK (stack CDKToolkit)."
  yes_no "¿Ejecuto 'cdk bootstrap aws://$ACCOUNT/$REGION'?" s || die "Sin bootstrap no se puede desplegar."
  (cd "$INFRA" && $CDK bootstrap "aws://$ACCOUNT/$REGION" --app "$PY app.py")
fi

# ------------------------------------------------------------------ 4. opciones + pruebas
bold "4/7 Opciones del stack"
CTX=()
if yes_no "¿Publicar el front (code/web) en S3 + CloudFront HTTPS?" s; then CTX+=(-c web=true); else CTX+=(-c web=false); fi
ask EMAIL "Correo para alarmas (vacío = sin correo)" ""
[ -n "$EMAIL" ] && CTX+=(-c "alarm_email=$EMAIL")
ask MAXAMT "Tope por cobro en MXN (PEY_MAX_AMOUNT_MXN; usa 1 mientras pruebas)" "5000"
CTX+=(-c "max_amount=$MAXAMT")
if yes_no "¿Correr pytest antes de desplegar?" s; then
  (cd "$BACKEND" && "$PY" -m pytest -q) || die "Las pruebas fallaron; no despliego."
fi

# ------------------------------------------------------------------ 5. deploy
bold "5/7 cdk deploy"
info "Comando: cdk deploy $STACK ${CTX[*]}"
yes_no "¿Desplegar ahora? (crea recursos con costo en $ACCOUNT/$REGION)" n || die "Cancelado."
mkdir -p "$(dirname "$OUTPUTS")"
(cd "$INFRA" && $CDK deploy "$STACK" --app "$PY app.py" "${CTX[@]}" \
    --require-approval broadening --outputs-file "$OUTPUTS")

# ------------------------------------------------------------------ 6. outputs
bold "6/7 Outputs"
out() { "$PY" - "$OUTPUTS" "$STACK" "$1" <<'PYEOF'
import json, sys
path, stack, key = sys.argv[1:4]
print(json.load(open(path)).get(stack, {}).get(key, ""))
PYEOF
}
API_BASE="$(out ApiBase)"; WEBHOOK_URL="$(out WebhookUrl)"; SECRET_ARN="$(out SecretArn)"
WEB_URL="$(out WebUrl)"; TABLE="$(out TableName)"
info "ApiBase:    $API_BASE"
info "WebhookUrl: $WEBHOOK_URL"
info "SecretArn:  $SECRET_ARN"
info "TableName:  $TABLE"
[ -n "$WEB_URL" ] && info "WebUrl:     $WEB_URL"
info "(guardados en $OUTPUTS; no contienen secretos)"

# ------------------------------------------------------------------ 7. secretos
bold "7/7 Secretos (Secrets Manager)"
info "Se leen sin eco y viajan por stdin; no quedan en archivos ni en el historial."
if yes_no "¿Cargar/actualizar PEY_API_KEY, PEY_WEBHOOK_SECRET y APP_SECRET ahora?" s; then
  K_API="" K_WH="" K_APP=""
  read_secret K_API "PEY_API_KEY"
  read_secret K_WH  "PEY_WEBHOOK_SECRET (whsec_..., si ya creaste el webhook en Pey)"
  if yes_no "¿Generar un APP_SECRET aleatorio nuevo? (invalida tokens de miembro existentes)" n; then
    K_APP="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(32))')"
  else
    read_secret K_APP "APP_SECRET"
  fi
  # stdin = valor actual (JSON) + 3 líneas nuevas; línea vacía conserva el valor actual.
  {
    aws secretsmanager get-secret-value --secret-id "$SECRET_ARN" --query SecretString --output text
    printf '%s\n%s\n%s\n' "$K_API" "$K_WH" "$K_APP"
  } | "$PY" -c '
import json, sys
lines = sys.stdin.read().split("\n")
cur = json.loads(lines[0] or "{}")
for k, v in zip(("PEY_API_KEY", "PEY_WEBHOOK_SECRET", "APP_SECRET"), lines[1:4]):
    if v.strip():
        cur[k] = v.strip()
pend = [k for k, v in cur.items() if v in ("", "CAMBIAR")]
if pend:
    sys.stderr.write("  Aún pendientes: " + ", ".join(pend) + "\n")
sys.stdout.write(json.dumps(cur))
' | aws secretsmanager put-secret-value --secret-id "$SECRET_ARN" --secret-string file:///dev/stdin --query VersionId --output text >/dev/null
  unset K_API K_WH K_APP
  info "Secreto actualizado."
  # Las Lambdas cachean el secreto en memoria: forzamos entornos nuevos cambiando la descripción.
  for fnkey in ApiFnName WebhookFnName RemindersFnName; do
    fn="$(out "$fnkey")"
    [ -n "$fn" ] && aws lambda update-function-configuration --function-name "$fn" \
        --description "Tanda Clara (secreto rotado $(date -u +%Y-%m-%dT%H:%MZ))" --query FunctionName --output text >/dev/null \
      && info "Reiniciada: $fn"
  done
fi

bold "Siguientes pasos"
cat <<EOF
  1. Panel de Pey -> Webhooks -> crear webhook con URL:
       $WEBHOOK_URL
     eventos: codi.qr.payment_received, codi.pn.payment_received, bank.account.updated.
     Copia el secreto whsec_... y vuelve a correr este script (paso 7) o usa el runbook (docs/06).
  2. Front: API_BASE = $API_BASE
EOF
if [ -n "$WEB_URL" ]; then
  echo "     Publicado en $WEB_URL (config.js trae apiBase). Tras cambiar code/web: make web"
else
  echo "     Edita API_BASE en code/web/index.html y publícalo (o redepliega con web=true)."
fi
cat <<EOF
  3. Prueba de humo:  curl -s ${API_BASE}/health
  4. Logs:            aws logs tail "$(out ApiFnLogGroup)" --follow --region $REGION
  5. Pago real de \$0.01: PEY_API_KEY=... python3 code/backend/scripts/smoke_pey.py --yes --poll 60
EOF
