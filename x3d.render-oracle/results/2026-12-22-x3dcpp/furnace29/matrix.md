# Disagreement matrix (MAE on object pixels, 0-255; grade AGREE <=2, NEAR <=8, FAR >8)

| scene | three|wgpu | three|x3dcpp | three|xite | wgpu|x3dcpp | wgpu|xite | x3dcpp|xite | centre px xite / three / wgpu / x3dcpp |
|---|--:|--:|--:|--:|--:|--:|---|
| ctrl_intensity05_m0_r1_c0.5 | 1.474 AGREE | 48.908 FAR | 1.079 AGREE | 48.087 FAR | 1.902 AGREE | 48.334 FAR | 137 / 137 / 138 / 186 |
| ctrl_intensity05_m1_r0.5_c1 | 2.297 NEAR | 6.94 NEAR | 0.633 AGREE | 4.981 NEAR | 2.492 NEAR | 6.689 NEAR | 186 / 186 / 188 / 192 |
| ctrl_intensity05_m1_r0_c1 | 2.297 NEAR | 3.116 NEAR | 0.633 AGREE | 1.158 AGREE | 2.492 NEAR | 2.889 NEAR | 186 / 186 / 188 / 188 |
| ctrl_intensity0_m0_r1_c0.5 | 1.357 AGREE | 4.463 NEAR | 2.339 NEAR | 4.41 NEAR | 2.258 NEAR | 3.653 NEAR | 0 / 0 / 0 / 0 |
| ctrl_intensity0_m1_r0.5_c1 | 1.357 AGREE | 4.463 NEAR | 2.339 NEAR | 4.41 NEAR | 2.258 NEAR | 3.653 NEAR | 0 / 0 / 0 / 0 |
| ctrl_intensity0_m1_r0_c1 | 1.357 AGREE | 4.463 NEAR | 2.339 NEAR | 4.41 NEAR | 2.258 NEAR | 3.653 NEAR | 0 / 0 / 0 / 0 |
| ctrl_noenv_m0_r1_c0.5 | 1.357 AGREE | 4.463 NEAR | 2.339 NEAR | 4.41 NEAR | 2.258 NEAR | 3.653 NEAR | 0 / 0 / 0 / 0 |
| ctrl_noenv_m1_r0.5_c1 | 1.357 AGREE | 4.463 NEAR | 2.339 NEAR | 4.41 NEAR | 2.258 NEAR | 3.653 NEAR | 0 / 0 / 0 / 0 |
| ctrl_noenv_m1_r0_c1 | 1.357 AGREE | 4.463 NEAR | 2.339 NEAR | 4.41 NEAR | 2.258 NEAR | 3.653 NEAR | 0 / 0 / 0 / 0 |
| exp2_a_unlit_default | 0.679 AGREE | 2.247 NEAR | 1.174 AGREE | 2.214 NEAR | 1.128 AGREE | 1.839 AGREE | 128 / 128 / 128 / 128 |
| exp2_b_legacy_default | 0.679 AGREE | 2.247 NEAR | 1.174 AGREE | 2.214 NEAR | 1.128 AGREE | 1.839 AGREE | 128 / 128 / 128 / 128 |
| exp2_c_physical_default | 2.926 NEAR | 5.207 NEAR | 1.705 AGREE | 3.252 NEAR | 3.589 NEAR | 4.628 NEAR | 186 / 186 / 188 / 188 |
| furnace_m0_r0.5_c0.5 | 1.809 AGREE | 63.743 FAR | 2.357 NEAR | 62.186 FAR | 2.15 NEAR | 62.531 FAR | 189 / 189 / 190 / 255 |
| furnace_m0_r0_c0.5 | 2.418 NEAR | 61.391 FAR | 3.189 NEAR | 60.122 FAR | 3.871 NEAR | 60.308 FAR | 189 / 189 / 191 / 255 |
| furnace_m0_r1_c0.5 | 1.585 AGREE | 64.029 FAR | 0.805 AGREE | 62.895 FAR | 2.047 NEAR | 64.067 FAR | 187 / 187 / 189 / 253 |
| furnace_m0_r1_c1 | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 255 / 255 / 255 / 255 |
| furnace_m1_r0.25_c1 | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 255 / 255 / 255 / 255 |
| furnace_m1_r0.5_c1 | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 255 / 255 / 255 / 255 |
| furnace_m1_r0.75_c1 | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 255 / 255 / 255 / 254 |
| furnace_m1_r0_c1 | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 0.0 AGREE | 255 / 255 / 255 / 255 |
| furnace_m1_r1_c1 | 0.0 AGREE | 16.0 FAR | 0.0 AGREE | 16.0 FAR | 0.0 AGREE | 16.0 FAR | 255 / 255 / 255 / 239 |
| half_m0_r0_c0.5 | 2.395 NEAR | 51.039 FAR | 3.006 NEAR | 48.943 FAR | 3.453 NEAR | 48.367 FAR | 138 / 138 / 140 / 188 |
| half_m0_r1_c0.5 | 1.474 AGREE | 48.908 FAR | 1.079 AGREE | 48.087 FAR | 1.902 AGREE | 48.334 FAR | 137 / 137 / 138 / 186 |
| half_m0_r1_c1 | 2.297 NEAR | 64.888 FAR | 0.633 AGREE | 62.913 FAR | 2.492 NEAR | 64.693 FAR | 186 / 186 / 188 / 252 |
| half_m1_r0.25_c1 | 2.297 NEAR | 6.94 NEAR | 0.633 AGREE | 4.981 NEAR | 2.492 NEAR | 6.689 NEAR | 186 / 186 / 188 / 192 |
| half_m1_r0.5_c1 | 2.297 NEAR | 6.94 NEAR | 0.633 AGREE | 4.981 NEAR | 2.492 NEAR | 6.689 NEAR | 186 / 186 / 188 / 192 |
| half_m1_r0.75_c1 | 2.297 NEAR | 2.16 NEAR | 0.633 AGREE | 2.127 NEAR | 2.492 NEAR | 1.939 AGREE | 186 / 186 / 188 / 187 |
| half_m1_r0_c1 | 2.297 NEAR | 3.116 NEAR | 0.633 AGREE | 1.158 AGREE | 2.492 NEAR | 2.889 NEAR | 186 / 186 / 188 / 188 |
| half_m1_r1_c1 | 2.297 NEAR | 11.861 FAR | 0.633 AGREE | 13.761 FAR | 2.492 NEAR | 11.714 FAR | 186 / 186 / 188 / 175 |

| pair | AGREE | NEAR | FAR |
|---|--:|--:|--:|
| three|wgpu | 18 | 11 | 0 |
| three|x3dcpp | 5 | 15 | 9 |
| three|xite | 20 | 9 | 0 |
| wgpu|x3dcpp | 7 | 13 | 9 |
| wgpu|xite | 10 | 19 | 0 |
| x3dcpp|xite | 8 | 12 | 9 |
