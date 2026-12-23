{ lib, hostTemplate ? builtins.fromJSON (builtins.readFile ../inventory/host-template.json) }:

let
  registry = import ../models/default.nix { inherit lib; homeDir = "<HOME_DIR>"; };
in
assert registry.invariantsOk;
assert builtins.length hostTemplate.roce_rails == 2;
{
  # Candidate config with pinned image_id (for upgraded spark-switch preflight)
  candidateConfig = hostTemplate // {
    models = registry.modelsWithImageId;
  };

  # Candidate config matching current live spark-switch schema (without image_id)
  legacyCandidateConfig = hostTemplate // {
    models = registry.modelsLegacy;
  };

  approvedImages = {
    schema_version = 1;
    required_rails = builtins.length hostTemplate.roce_rails;
    ranks = { head = 0; worker = 1; };
    models = registry.approvedImages;
    rollback_images = registry.rollbackImages;
  };
}
