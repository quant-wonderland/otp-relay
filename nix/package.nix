{ buildPythonApplication, setuptools, pytestCheckHook, src }:

buildPythonApplication {
  pname = "otp-relay";
  version = "1.0.0";
  pyproject = true;
  inherit src;

  build-system = [ setuptools ];
  nativeCheckInputs = [ pytestCheckHook ];
  pythonImportsCheck = [ "otp_relay.cli" ];

  meta.mainProgram = "otp-relay";
}
