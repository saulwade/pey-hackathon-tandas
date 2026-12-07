#!/usr/bin/env bash
# Levanta WordPress + WooCommerce + el plugin, y lo configura contra el backend simulado.
# Requiere: Docker, y el backend simulado corriendo (backend_sim.py) con el mismo APP_SECRET.
#   export APP_SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
#   python3 code/bounty-woocommerce/dev/backend_sim.py &
#   bash code/bounty-woocommerce/dev/setup_wp.sh
# Al terminar: docker compose -f code/bounty-woocommerce/dev/docker-compose.yml down -v
set -euo pipefail
cd "$(dirname "$0")"
: "${APP_SECRET:?Define APP_SECRET (el mismo que usa backend_sim.py)}"
STORE_ID="${STORE_ID:-tienda-demo}"
API_URL="${API_URL:-http://host.docker.internal:8787}"
ADMIN_PASS="${WP_ADMIN_PASSWORD:-$(python3 -c 'import secrets;print(secrets.token_urlsafe(12))')}"
TOKEN=$(APP_SECRET="$APP_SECRET" python3 ../../backend/scripts/make_store_token.py "$STORE_ID")

docker compose up -d db wordpress
wp() { docker compose run --rm -T cli wp "$@"; }
for _ in $(seq 1 60); do wp core version >/dev/null 2>&1 && break; sleep 2; done

if ! wp core is-installed >/dev/null 2>&1; then
  wp core install --url=http://localhost:8889 --title="Tienda Demo CoDi" --admin_user=admin \
     --admin_password="$ADMIN_PASS" --admin_email=admin@example.test --skip-email
  echo "Usuario admin creado; contraseña en dev/.wp-admin-pass (ignorado por git)"
  umask 077; echo "$ADMIN_PASS" > .wp-admin-pass
fi
wp core update && wp core update-db  # la imagen puede traer un WP más viejo que el mínimo de WooCommerce
wp language core install es_MX --activate >/dev/null 2>&1 || true
wp plugin install woocommerce --activate
wp plugin activate pey-codi-gateway
wp option update woocommerce_currency MXN
wp option update woocommerce_default_country "MX:CMX"
wp option update woocommerce_store_address "Calle Falsa 123"
wp option update woocommerce_store_city "Ciudad de México"
wp option update woocommerce_store_postcode "06000"
wp option update woocommerce_onboarding_profile '{"skipped":true}' --format=json
wp option update woocommerce_coming_soon no
wp rewrite structure '/%postname%/' --hard
# Configuración de la pasarela (modo desarrollo: http solo hacia host.docker.internal)
wp option update woocommerce_pey_codi_settings "$(python3 -c '
import json,sys; print(json.dumps({"enabled":"yes","title":"Pagar con CoDi","description":"Escanea un código QR con la app de tu banco.",
"api_base":sys.argv[1],"store_id":sys.argv[2],"store_token":sys.argv[3],"dev_mode":"yes"}))' "$API_URL" "$STORE_ID" "$TOKEN")" --format=json
# Producto de prueba
if [ -z "$(wp post list --post_type=product --name=taza-codi --field=ID)" ]; then
  # shellcheck disable=SC2016  # es PHP, no shell
  wp eval '$p = new WC_Product_Simple(); $p->set_name("Taza CoDi"); $p->set_slug("taza-codi"); $p->set_regular_price("149.50"); $p->set_virtual(true); $p->set_status("publish"); echo $p->save(), PHP_EOL;'
fi
# Página de checkout clásica (shortcode) además de la de bloques
if [ -z "$(wp post list --post_type=page --name=pago-clasico --field=ID)" ]; then
  ID=$(wp post create --post_type=page --post_status=publish --post_title="Pago clásico" --post_name=pago-clasico \
       --post_content='[woocommerce_checkout]' --porcelain)
  echo "Página de checkout clásico: $ID"
fi
echo "Listo: http://localhost:8889  (admin: admin / ver dev/.wp-admin-pass)"
