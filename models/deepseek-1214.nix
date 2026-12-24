{ homeDir ? "<HOME_DIR>" }:

let
  # Pinned December 24, 2026 release (TensorFold recipe v1.6.1)
  activeRelease = {
    rev = "1035d447827b390a0c5e188dbb744d1b74265940";
    shortRev = "1035d44";
    image = "tensorfold-dsv41:elle-1214-1035d44";
    imageId = "sha256:26bd4a1c9560f2a445cc59fc556386925c547531a000c9a96b0e4aa53f399c28";
    directory = "${homeDir}/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks";
    container = "dsv41-1214-exl3-tf";
    minGib = 110;
  };
in
{
  inherit activeRelease;

  rollbackImages = {
    "f8a3630" = {
      image = "tensorfold-dsv41:elle-1214-f8a3630";
      image_id = "sha256:09121ee5470ef682d094dbf0e3cd1dbd939c5e4578326612d340c2af35af016e";
    };
    "e3571c7" = {
      image = "tensorfold-dsv41:elle-1214-e3571c7";
      image_id = "sha256:69d7df8178a8df051b458f6b6eb79ff2e7b3b9ac49e1e9d4ba8c07ccbc1dac99";
    };
    "7a7a9e3" = {
      image = "tensorfold-dsv41:elle-1214-7a7a9e3";
      image_id = "sha256:e25f7ca08593e64e36b21b8c655c0a8dcff0c265048e67596c8b1196284ddb85";
    };
    "67f7fe4" = {
      image = "tensorfold-dsv41:elle-1214-67f7fe4";
      image_id = "sha256:8b676eb623166309cabd3528826d1a431ac8d5a5df4069783ee814767b5f7101";
    };
    "f740dc9" = {
      image = "tensorfold-dsv41:elle-1214-f740dc9";
      image_id = "sha256:0f2f6dbc481ce92886db04e92da655e2b40622cfb587b80d97ab7fa129aa4a26";
    };
  };

  models = {
    "DeepSeek-V4.1-Flash-1214-EXL3" = {
      upstream = "DeepSeek-V4.1-Flash-1214";
      directory = activeRelease.directory;
      container = activeRelease.container;
      image = activeRelease.image;
      image_id = activeRelease.imageId;
      min_gib = activeRelease.minGib;
      ready_file = "${homeDir}/.local/state/dsv41-1214/prepared";
      start_env = {
        PREPARE = "0";
      };
    };

    "DeepSeek-V4.1-Flash-1214-DERISKED-EXL3" = {
      upstream = "DeepSeek-V4.1-Flash-1214-DERISKED";
      directory = activeRelease.directory;
      container = activeRelease.container;
      image = activeRelease.image;
      image_id = activeRelease.imageId;
      min_gib = activeRelease.minGib;
      ready_file = "${homeDir}/.local/state/dsv41-1214-derisked/prepared";
      start_env = {
        DERISKED = "1";
        PREPARE = "0";
        STATE_DIR = "${homeDir}/.local/state/dsv41-1214-derisked";
      };
    };
  };
}
