# Tanda Clara — atajos de desarrollo y despliegue.  `make help` para ver todo.
# Variables (sobrescribibles):  make deploy WEB=false ALARM_EMAIL=tu@correo.mx MAX_AMOUNT=1
SHELL       := /bin/bash
ROOT        := $(CURDIR)
BACKEND     := $(ROOT)/code/backend
INFRA       := $(BACKEND)/infra
WEB_DIR     := $(ROOT)/code/web
VENV_PY     := $(BACKEND)/.venv/bin/python
PY          ?= $(if $(wildcard $(VENV_PY)),$(VENV_PY),python3)
CDK         ?= npx -y aws-cdk@2
WEB         ?= true
ALARM_EMAIL ?=
MAX_AMOUNT  ?=
LEGACY_SCAN ?=
ZIP_NAME    ?= pey-hackathon-kit-v2.zip
ZIP_OUT     ?= $(abspath $(ROOT)/../$(ZIP_NAME))

CTX := -c web=$(WEB) \
       $(if $(ALARM_EMAIL),-c alarm_email=$(ALARM_EMAIL)) \
       $(if $(MAX_AMOUNT),-c max_amount=$(MAX_AMOUNT)) \
       $(if $(LEGACY_SCAN),-c legacy_scan=$(LEGACY_SCAN))
CDK_RUN := cd $(INFRA) && $(CDK) --app "$(PY) app.py"

# confirm: pide escribir "si" (POSIX; sin read -p para no depender de bash)
define confirm
	@printf '%s\nEscribe "si" para continuar: ' "$(1)"; read ans; [ "$$ans" = "si" ] || { echo "Cancelado."; exit 1; }
endef

.DEFAULT_GOAL := help
.PHONY: help venv test synth diff deploy web destroy deploy-guided secrets web-local lint php-lint zip clean

help: ## Muestra esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "  Variables: WEB=$(WEB) ALARM_EMAIL=$(ALARM_EMAIL) MAX_AMOUNT=$(MAX_AMOUNT) PY=$(PY)"

venv: ## Crea code/backend/.venv e instala requirements-dev.txt
	cd $(BACKEND) && python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt

test: ## Corre pytest (memoria + DynamoDB/moto + síntesis CDK)
	cd $(BACKEND) && $(PY) -m pytest -q

synth: ## cdk synth sin cuenta AWS (plantilla en code/backend/infra/cdk.out)
	$(CDK_RUN) synth --quiet $(CTX)
	@echo "OK: $(INFRA)/cdk.out/TandaClaraStack.template.json"

diff: ## cdk diff contra lo desplegado (requiere credenciales)
	$(CDK_RUN) diff $(CTX)

deploy: test ## Despliega el stack (pide confirmación; requiere credenciales y bootstrap)
	$(call confirm,Vas a desplegar TandaClaraStack en la cuenta/región de tu perfil AWS actual (WEB=$(WEB)).)
	$(CDK_RUN) deploy $(CTX) --require-approval broadening --outputs-file cdk.out/outputs.json
	@echo "Outputs guardados en $(INFRA)/cdk.out/outputs.json. Siguientes pasos: docs/06-arquitectura.md (Runbook)."

web: ## Igual que deploy pero forzando WEB=true (front en S3 + CloudFront HTTPS)
	@$(MAKE) --no-print-directory deploy WEB=true

deploy-guided: ## Despliegue guiado interactivo (scripts/deploy.sh)
	bash $(ROOT)/scripts/deploy.sh

secrets: ## Sube PEY_API_KEY/PEY_WEBHOOK_SECRET de code/backend/.env a Secrets Manager (sin imprimirlos)
	cd $(ROOT)/code/backend && $(PY) scripts/load_secrets.py

destroy: ## Borra el stack (pide confirmación). La tabla DynamoDB se CONSERVA (Retain)
	$(call confirm,Vas a DESTRUIR TandaClaraStack (Lambdas, API, secreto, front). La tabla DynamoDB se conserva.)
	$(CDK_RUN) destroy --force $(CTX)

web-local: ## Sirve code/web en http://localhost:8080 (prueba local del front)
	cd $(WEB_DIR) && $(PY) -m http.server 8080 --bind 127.0.0.1

lint: php-lint ## Compila Python, shellcheck de scripts y php -l
	$(PY) -m compileall -q $(BACKEND)/tanda_core $(BACKEND)/orders_core $(BACKEND)/shopify_core $(BACKEND)/handlers $(INFRA) $(BACKEND)/scripts
	@if command -v shellcheck >/dev/null; then shellcheck $(ROOT)/scripts/*.sh; else echo "(shellcheck no instalado: omitido)"; fi
	bash -n $(ROOT)/scripts/deploy.sh

php-lint: ## php -l de todos los .php del plugin WooCommerce
	@if ! command -v php >/dev/null; then echo "(php no instalado: omitido; CI sí lo corre)"; exit 0; fi; \
	 status=0; for f in $$(find $(ROOT)/code/bounty-woocommerce -name '*.php' -not -path '*/vendor/*'); do \
	   php -l "$$f" >/dev/null || status=1; done; \
	 [ $$status -eq 0 ] && echo "php -l OK" || exit 1

zip: ## Genera ../pey-hackathon-kit-v2.zip sin .git, .env, caches, cdk.out, node_modules, .venv ni .claude
	@rm -f "$(ZIP_OUT)"
	cd $(ROOT)/.. && zip -qr "$(ZIP_OUT)" "$(notdir $(ROOT))" \
	  -x '*/.git' '*/.git/*' '*/.env' '*/.env.*' '*/__pycache__/*' '*.pyc' '*/cdk.out/*' '*.local.json' '*.local.txt' \
	     '*/node_modules/*' '*/.venv/*' '*/venv/*' '*/.claude/*' '*/.pytest_cache/*' '*/.DS_Store'
	@# .env.example sí se incluye (no contiene secretos)
	cd $(ROOT)/.. && find "$(notdir $(ROOT))" -name '.env.example' -not -path '*/node_modules/*' -not -path '*/.claude/*' | zip -q "$(ZIP_OUT)" -@
	@if unzip -l "$(ZIP_OUT)" | grep -E '(/\.env$$|/\.git/|/\.claude/|whsec_)' ; then echo "ERROR: el zip contiene archivos prohibidos"; exit 1; fi
	@ls -lh "$(ZIP_OUT)"

clean: ## Borra cdk.out y caches
	rm -rf $(INFRA)/cdk.out $(BACKEND)/.pytest_cache
	find $(BACKEND) -name __pycache__ -type d -prune -exec rm -rf {} +
