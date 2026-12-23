{ lib, homeDir ? "<HOME_DIR>" }:

let
  glm = import ./glm.nix { inherit homeDir; };
  deepseek = import ./deepseek-1214.nix { inherit homeDir; };

  allModels = glm.models // deepseek.models;

  isValidSha256 = id:
    builtins.isString id && builtins.match "sha256:[0-9a-f]{64}" id != null;

  modelNames = builtins.attrNames allModels;
  upstreams = map (name: allModels.${name}.upstream) modelNames;
  uniqueUpstreams = lib.unique upstreams;

  # Strip image_id for legacy/strict comparison against current live spark-switch config
  stripImageId = model: builtins.removeAttrs model [ "image_id" ];

  # Approved image-ID manifest keyed by switcher alias
  approvedImages = lib.mapAttrs (_: m: {
    image = m.image;
    image_id = m.image_id;
    container = m.container;
  }) allModels;

  invariantsOk =
    assert builtins.length modelNames == 5;
    assert builtins.length upstreams == builtins.length uniqueUpstreams;
    assert lib.all (name:
      let m = allModels.${name}; in
      isValidSha256 m.image_id
      && m.min_gib >= 96
      && m.min_gib <= 120
      && builtins.isString m.image
      && builtins.isString m.container
      && builtins.isString m.directory
    ) modelNames;
    true;
in
{
  inherit invariantsOk approvedImages;
  modelsWithImageId = allModels;
  modelsLegacy = lib.mapAttrs (_: stripImageId) allModels;
  rollbackImages = deepseek.rollbackImages;
  provenance = glm.provenance;
}
