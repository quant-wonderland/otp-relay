{
  description = "Relay SMS verification codes from an iPhone to login scripts";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-24.11";

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      python = pkgs.python3;
      package = python.pkgs.callPackage ./nix/package.nix { src = self; };
    in {
      packages.${system}.default = package;

      nixosModules.default = import ./nix/nixos-module.nix { inherit self; };

      devShells.${system}.default = pkgs.mkShell {
        packages = [ (python.withPackages (ps: [ ps.pytest ])) pkgs.ruff ];
        shellHook = ''
          export PYTHONPATH="$PWD''${PYTHONPATH:+:$PYTHONPATH}"
        '';
      };

      checks.${system} = {
        # Building the package runs the unit tests.
        inherit package;

        formatting = pkgs.runCommand "otp-relay-formatting" {
          nativeBuildInputs = [ pkgs.ruff ];
        } ''
          cd ${self}
          ruff check --no-cache .
          ruff format --no-cache --check .
          touch "$out"
        '';

        nixos-module = pkgs.testers.runNixOSTest
          (import ./nix/module-test.nix { inherit self; });
      };
    };
}
