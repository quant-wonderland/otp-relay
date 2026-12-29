#!/usr/bin/env python3
"""Build the unsigned iPhone Shortcut plist for forwarding an SMS to /v1/code.

The generated file has to be signed as an AEA1 shortcut before recent iOS versions
will import it. The repository ships a ready-to-import signed ForwardOTP.shortcut.
"""
from __future__ import annotations

import argparse
import plistlib
import uuid
from pathlib import Path

OBJECT = "\ufffc"


def uid() -> str:
    return str(uuid.uuid4()).upper()


def action(identifier: str, name: str, **params):
    output_id = uid()
    params.update(UUID=output_id, CustomOutputName=name)
    return (
        {
            "WFWorkflowActionIdentifier": "is.workflow.actions." + identifier,
            "WFWorkflowActionParameters": params,
        },
        output_id,
    )


def token_string(prefix: str = "", item=None, suffix: str = "") -> dict:
    attachments = {}
    if item is not None:
        attachments["{%d, 1}" % len(prefix)] = item
    return {
        "WFSerializationType": "WFTextTokenString",
        "Value": {
            "string": prefix + (OBJECT if item is not None else "") + suffix,
            "attachmentsByRange": attachments,
        },
    }


def attachment(item: dict) -> dict:
    return {"WFSerializationType": "WFTextTokenAttachment", "Value": item}


def dictionary(*items: dict) -> dict:
    return {
        "WFSerializationType": "WFDictionaryFieldValue",
        "Value": {"WFDictionaryFieldValueItems": list(items)},
    }


config_action, config_id = action("gettext", "转发配置", WFTextActionText="")
config_ref = {"Type": "ActionOutput", "OutputUUID": config_id, "OutputName": "转发配置"}
split_action, split_id = action(
    "text.split",
    "配置项",
    text=token_string(item=config_ref),
    WFTextSeparator="Custom",
    WFTextCustomSeparator="|",
)
split_ref = {"Type": "ActionOutput", "OutputUUID": split_id, "OutputName": "配置项"}
host_action, host_id = action(
    "getitemfromlist",
    "服务器地址",
    WFInput=attachment(split_ref),
    WFItemSpecifier="First Item",
)
host_ref = {"Type": "ActionOutput", "OutputUUID": host_id, "OutputName": "服务器地址"}
key_action, key_id = action(
    "getitemfromlist",
    "转发凭据",
    WFInput=attachment(split_ref),
    WFItemSpecifier="Last Item",
)
key_ref = {"Type": "ActionOutput", "OutputUUID": key_id, "OutputName": "转发凭据"}

header = {
    "WFItemType": 0,
    "WFKey": token_string("Authorization"),
    "WFValue": token_string("Bearer ", key_ref),
}
message = {
    "WFItemType": 0,
    "WFKey": token_string("message"),
    "WFValue": token_string("", {"Type": "ExtensionInput"}),
}
send_action, send_id = action(
    "downloadurl",
    "发送结果",
    WFURL=token_string("https://", host_ref, "/v1/code"),
    WFHTTPMethod="POST",
    WFHTTPHeaders=dictionary(header),
    WFHTTPBodyType="JSON",
    WFJSONValues=dictionary(message),
)

actions = [config_action, split_action, host_action, key_action, send_action]

shortcut = {
    "WFWorkflowName": "转发验证码",
    "WFWorkflowClientVersion": "2605.0.5",
    "WFWorkflowMinimumClientVersion": 900,
    "WFWorkflowMinimumClientVersionString": "900",
    "WFWorkflowTypes": [],
    "WFWorkflowInputContentItemClasses": ["WFStringContentItem"],
    "WFWorkflowOutputContentItemClasses": [],
    "WFWorkflowHasShortcutInputVariables": True,
    "WFWorkflowHasOutputFallback": False,
    "WFWorkflowIcon": {
        "WFWorkflowIconStartColor": 4292093695,
        "WFWorkflowIconGlyphNumber": 61440,
    },
    "WFWorkflowImportQuestions": [
        {
            "ActionIndex": 0,
            "Category": "Parameter",
            "ParameterKey": "WFTextActionText",
            "DefaultValue": "",
            "Text": "粘贴配置串：服务器地址|转发凭据。例如 otp.example.com|forward-...",
        }
    ],
    "WFWorkflowActions": actions,
}

params = [a["WFWorkflowActionParameters"] for a in actions]
assert params[1]["text"]["Value"]["attachmentsByRange"]["{0, 1}"]["OutputUUID"] == params[0]["UUID"]
assert params[2]["WFInput"]["Value"]["OutputUUID"] == params[1]["UUID"]
assert params[3]["WFInput"]["Value"]["OutputUUID"] == params[1]["UUID"]
assert params[2]["WFItemSpecifier"] == "First Item"
assert params[3]["WFItemSpecifier"] == "Last Item"
assert params[4]["WFURL"]["Value"]["attachmentsByRange"]["{8, 1}"]["OutputUUID"] == params[2]["UUID"]
assert params[4]["WFJSONValues"]["Value"]["WFDictionaryFieldValueItems"][0]["WFValue"]["Value"]["attachmentsByRange"]["{0, 1}"] == {"Type": "ExtensionInput"}
assert params[4]["WFJSONValues"]["Value"]["WFDictionaryFieldValueItems"][0]["WFKey"]["Value"]["string"] == "message"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        default=str(Path(__file__).with_name("ForwardOTP.unsigned.shortcut")),
    )
    args = parser.parse_args()
    target = Path(args.out)
    with target.open("wb") as fh:
        plistlib.dump(shortcut, fh, fmt=plistlib.FMT_BINARY, sort_keys=False)
    print("wrote", target, target.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
