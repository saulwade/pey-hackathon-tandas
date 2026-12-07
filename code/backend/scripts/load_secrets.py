#!/usr/bin/env python3
"""Carga los secretos de code/backend/.env en Secrets Manager (TandaClaraStack) y reinicia las Lambdas.

Uso (tras `cdk deploy`, con credenciales AWS):  python3 scripts/load_secrets.py
- Toma PEY_API_KEY y PEY_WEBHOOK_SECRET de .env (o del entorno). Los vacíos conservan el valor actual.
- APP_SECRET: si el actual es un marcador o es corto, genera uno aleatorio (nunca se escribe en disco).
- Nunca imprime valores: solo nombres y si quedaron configurados.
"""
import json
import os
import secrets
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _env import load_env  # noqa: E402

import boto3  # noqa: E402

STACK = "TandaClaraStack"
PLACEHOLDERS = {"", "CAMBIAR", "cambiar"}


def main() -> None:
    load_env()
    region = os.environ.get("AWS_REGION") or boto3.session.Session().region_name or "us-east-1"
    cfn = boto3.client("cloudformation", region_name=region)
    outs = {o["OutputKey"]: o["OutputValue"] for o in cfn.describe_stacks(StackName=STACK)["Stacks"][0].get("Outputs", [])}
    sm = boto3.client("secretsmanager", region_name=region)
    arn = outs["SecretArn"]
    cur = json.loads(sm.get_secret_value(SecretId=arn)["SecretString"] or "{}")

    changed = []
    for k in ("PEY_API_KEY", "PEY_WEBHOOK_SECRET"):
        v = (os.environ.get(k) or "").strip()
        if v and v != cur.get(k):
            cur[k] = v
            changed.append(k)
    if cur.get("APP_SECRET", "") in PLACEHOLDERS or len(cur.get("APP_SECRET", "")) < 24:
        cur["APP_SECRET"] = secrets.token_urlsafe(32)
        changed.append("APP_SECRET (generado)")

    if changed:
        sm.put_secret_value(SecretId=arn, SecretString=json.dumps(cur))
        lam = boto3.client("lambda", region_name=region)
        stamp = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
        for key in ("ApiFnName", "WebhookFnName", "RemindersFnName"):
            if outs.get(key):
                lam.update_function_configuration(FunctionName=outs[key], Description=f"Tanda Clara (secreto {stamp})")
    print("Actualizados:", ", ".join(changed) or "nada (ya estaban)")
    for k in ("PEY_API_KEY", "PEY_WEBHOOK_SECRET", "APP_SECRET"):
        print(f"  {k}: {'configurado' if cur.get(k, '') not in PLACEHOLDERS else 'PENDIENTE'}")


if __name__ == "__main__":
    main()
