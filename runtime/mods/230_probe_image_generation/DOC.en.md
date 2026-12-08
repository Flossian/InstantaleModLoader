# `230_probe_image_generation`

Records the backend and the exit of image generation. Groundwork for moving image enhancement from DLL replacement to a loader MOD, measuring (1) whether only the selected method is imported, (2) whether there is a single exit of generation, and (3) when the checkpoint, TAESD and VAE are decided and whether they are rebuilt when the settings change. It sets flags in the upper layers (anime, photorealistic, img2img) and leaves the arguments at the lower exit. The method is not specified by name but obtained from `sys.modules` and an observer at the moment of import. The output is `out\image_generation.log` / `out\image_generation.jsonl`. The reading is settled (GAME.md §2.33, VERIFICATION_LOG.md §2.86), and the procedure on the writing side is in VERIFICATION.md §3.65

<!-- ja-source: 0=da39a3ee5e 1=717147a00e -->
