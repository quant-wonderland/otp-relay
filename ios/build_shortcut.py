#!/usr/bin/env python3
"""Build the unsigned iPhone Shortcut plist for forwarding an SMS to /v1/code.

The generated file has to be signed as an AEA1 shortcut before recent iOS versions
will import it. The repository ships a ready-to-import signed ForwardOTP.shortcut.
"""

import argparse
import plistlib
import uuid
from pathlib import Path

ATTACHMENT_PLACEHOLDER = "\ufffc"


def workflow_action(
    identifier: str, output_name: str, **parameters: object
) -> tuple[dict[str, object], str]:
    output_id = str(uuid.uuid4()).upper()
    parameters.update(UUID=output_id, CustomOutputName=output_name)
    return (
        {
            "WFWorkflowActionIdentifier": "is.workflow.actions." + identifier,
            "WFWorkflowActionParameters": parameters,
        },
        output_id,
    )


def token_string(
    prefix: str = "", reference: dict[str, str] | None = None, suffix: str = ""
) -> dict[str, object]:
    attachments = {}
    text = prefix + suffix
    if reference is not None:
        attachments["{%d, 1}" % len(prefix)] = reference
        text = prefix + ATTACHMENT_PLACEHOLDER + suffix
    return {
        "WFSerializationType": "WFTextTokenString",
        "Value": {
            "string": text,
            "attachmentsByRange": attachments,
        },
    }


def token_attachment(reference: dict[str, str]) -> dict[str, object]:
    return {"WFSerializationType": "WFTextTokenAttachment", "Value": reference}


def dictionary_field(*items: dict[str, object]) -> dict[str, object]:
    return {
        "WFSerializationType": "WFDictionaryFieldValue",
        "Value": {"WFDictionaryFieldValueItems": list(items)},
    }


def build_workflow() -> dict[str, object]:
    config_action, config_id = workflow_action(
        "gettext", "转发配置", WFTextActionText=""
    )
    config_ref = {
        "Type": "ActionOutput",
        "OutputUUID": config_id,
        "OutputName": "转发配置",
    }
    split_action, split_id = workflow_action(
        "text.split",
        "配置项",
        text=token_string(reference=config_ref),
        WFTextSeparator="Custom",
        WFTextCustomSeparator="|",
    )
    split_ref = {"Type": "ActionOutput", "OutputUUID": split_id, "OutputName": "配置项"}
    host_action, host_id = workflow_action(
        "getitemfromlist",
        "服务器地址",
        WFInput=token_attachment(split_ref),
        WFItemSpecifier="First Item",
    )
    host_ref = {
        "Type": "ActionOutput",
        "OutputUUID": host_id,
        "OutputName": "服务器地址",
    }
    key_action, key_id = workflow_action(
        "getitemfromlist",
        "转发凭据",
        WFInput=token_attachment(split_ref),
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
    send_action, _ = workflow_action(
        "downloadurl",
        "发送结果",
        WFURL=token_string("https://", host_ref, "/v1/code"),
        WFHTTPMethod="POST",
        WFHTTPHeaders=dictionary_field(header),
        WFHTTPBodyType="JSON",
        WFJSONValues=dictionary_field(message),
    )

    actions = [config_action, split_action, host_action, key_action, send_action]

    return {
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        default=str(Path(__file__).with_name("ForwardOTP.unsigned.shortcut")),
    )
    args = parser.parse_args()
    target = Path(args.out)
    with target.open("wb") as fh:
        plistlib.dump(build_workflow(), fh, fmt=plistlib.FMT_BINARY, sort_keys=False)
    print("wrote", target, target.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
