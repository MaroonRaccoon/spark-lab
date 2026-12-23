{ homeDir ? "<HOME_DIR>" }:

{
  provenance = {
    "GLM-5.3-Flash-EXL3" = {
      gitRev = null;
      note = "Directory has no .git metadata as of 2026-12-22; pinned by verified full Docker image ID.";
    };
    "GLM-5.3-Flash-EXL3-Ablit" = {
      gitRev = "6c55c20da31a02d6d381a268fa42f8a9ebe0c5d2";
      note = "1104 launcher with local dual-RoCE guard in scripts/nodes.sh.";
    };
    "GLM-Steam-320B-A18B-v2-EXL3" = {
      gitRev = "ccfc2be6681f76d3dcd9bc1e83865cccc8ec5a00";
      note = "1210 launcher with local dual-RoCE guard and prepare.sh adjustment.";
    };
  };

  models = {
    "GLM-5.3-Flash-EXL3" = {
      upstream = "GLM-5.3-Flash-EXL3";
      directory = "${homeDir}/GLM-5.3-Flash-1210-TP2-matched";
      container = "glm53-spark";
      image = "tensorfold-glm53-spark:1210-matched-video-d9244d16f2dc";
      image_id = "sha256:b11b7677f91c11922b9224954602374bb37522a864b3e041688c450de6092bd2";
      min_gib = 100;
      start_env = { };
    };

    "GLM-5.3-Flash-EXL3-Ablit" = {
      upstream = "GLM-5.3-Flash-EXL3-Ablit";
      directory = "${homeDir}/GLM-5.3-Flash-DGX-Sparks-1104";
      container = "glm53-spark";
      image = "tensorfold-glm53-spark:5e43b816c610";
      image_id = "sha256:c3a33556765de6b53d286e1eb3ba6e177f1816e88793c6fcbe1f7e708a0771bb";
      min_gib = 100;
      ready_file = "${homeDir}/.local/state/spark-switch/ablit-eval/glm-weights-ready";
      start_env = {
        ABLIT = "1";
        MODEL_SOURCE = "download";
        WORKER_WEIGHTS = "check";
        STATE_DIR = "${homeDir}/.local/state/glm53-spark-ablit";
        WORKER_STATE_DIR = "${homeDir}/.local/state/glm53-spark-ablit";
        CACHE_DIR = "${homeDir}/.cache/aevonix-glm53/cache-ablit";
        WORKER_CACHE_DIR = "${homeDir}/.cache/aevonix-glm53/cache-ablit";
        SERVED_NAME = "GLM-5.3-Flash-EXL3-Ablit";
      };
    };

    "GLM-Steam-320B-A18B-v2-EXL3" = {
      upstream = "GLM-Steam-320B-A18B-v2-EXL3";
      directory = "${homeDir}/GLM-5.3-Flash-1210-DGX-Spark";
      container = "glm-steam-spark";
      image = "tensorfold-glm53-spark:8b2dac68b20b";
      image_id = "sha256:3c213aa8b8788bf1cc7c88ffb2703ddb13b6b5671cab23bf9bff83fd8bb84ef3";
      min_gib = 100;
      ready_file = "${homeDir}/.cache/aevonix-glm-steam/f5763243/.revision";
      start_env = { };
    };
  };
}
