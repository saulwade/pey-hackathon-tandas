#!/usr/bin/env python3
"""Entrada CDK. Sintetiza sin cuenta AWS (stack agnóstico de cuenta); ver contexto en tanda_stack.py."""
import os

import aws_cdk as cdk
from tanda_stack import TandaStack

app = cdk.App()
account = app.node.try_get_context("account") or os.environ.get("CDK_DEFAULT_ACCOUNT")
region = app.node.try_get_context("region") or os.environ.get("CDK_DEFAULT_REGION") or "us-east-1"
TandaStack(app, "TandaClaraStack", env=cdk.Environment(account=account, region=region),
           description="Tanda Clara (Hackaton Pey/CoDi 2026): API + webhooks + recordatorios")
cdk.Tags.of(app).add("proyecto", "tanda-clara")
app.synth()
