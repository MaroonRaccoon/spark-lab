{
  description = "Declarative configuration, image-ID pinning, and shadow verification for Mapa's two DGX Sparks";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

  outputs = { self, nixpkgs }:
    let
      lib = nixpkgs.lib;
      forSystems = f: lib.genAttrs [ "x86_64-linux" "aarch64-linux" ]
        (system: f system nixpkgs.legacyPackages.${system});

      rendered = import ./render/spark-switch.nix { inherit lib; };
      expectedModels = builtins.fromJSON (builtins.readFile ./tests/expected-models.json);
      expectedImages = builtins.fromJSON (builtins.readFile ./tests/expected-images.json);
    in
    {
      packages = forSystems (_: pkgs: {
        default = pkgs.writeText "spark-switch-candidate.json" (builtins.toJSON rendered.candidateConfig + "\n");
        spark-switch-config = pkgs.writeText "spark-switch-candidate.json" (builtins.toJSON rendered.candidateConfig + "\n");
        spark-switch-legacy = pkgs.writeText "spark-switch-legacy.json" (builtins.toJSON rendered.legacyCandidateConfig + "\n");
        approved-images = pkgs.writeText "approved-images.json" (builtins.toJSON rendered.approvedImages + "\n");
      });

      checks = forSystems (system: pkgs: {
        models-snapshot =
          if rendered.candidateConfig.models != expectedModels then
            throw "Rendered models differ from tests/expected-models.json"
          else
            pkgs.runCommandLocal "check-models-snapshot" { } ''
              test -s ${self.packages.${system}.spark-switch-config}
              printf '%s\n' '${system}' > "$out"
            '';

        approved-images-snapshot =
          if rendered.approvedImages != expectedImages then
            throw "Rendered approved-images differ from tests/expected-images.json"
          else
            pkgs.runCommandLocal "check-approved-images-snapshot" { } ''
              test -s ${self.packages.${system}.approved-images}
              printf '%s\n' '${system}' > "$out"
            '';

        python-tests = pkgs.runCommandLocal "check-python-tests" {
          nativeBuildInputs = [ pkgs.python3 ];
        } ''
          export PYTHONDONTWRITEBYTECODE=1
          export PYTHONPATH="${self}/render:${self}/switcher"
          python3 -m unittest discover -s ${self}/switcher -p 'test_*.py' -v
          python3 -m unittest discover -s ${self}/tests -p 'test_*.py' -v
          printf 'ok\n' > "$out"
        '';
      });
    };
}
