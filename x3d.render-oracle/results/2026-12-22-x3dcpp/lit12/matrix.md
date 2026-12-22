# Disagreement matrix (MAE on object pixels, 0-255; grade AGREE <=2, NEAR <=8, FAR >8)

| scene | three|wgpu | three|x3dcpp | three|xite | wgpu|x3dcpp | wgpu|xite | x3dcpp|xite | centre px xite / three / wgpu / x3dcpp |
|---|--:|--:|--:|--:|--:|--:|---|
| lit_dir_diffuse_colour | 0.705 AGREE | 2.014 NEAR | 0.513 AGREE | 1.888 AGREE | 0.682 AGREE | 1.959 AGREE |  /  /  /  |
| lit_dir_specular | 2.956 NEAR | 3.685 NEAR | 3.098 NEAR | 1.258 AGREE | 0.598 AGREE | 1.021 AGREE |  /  /  /  |
| lit_emissive_ambient | 0.249 AGREE | 1.238 AGREE | 0.252 AGREE | 1.218 AGREE | 0.296 AGREE | 1.19 AGREE |  /  /  /  |
| lit_fog_linear | 0.927 AGREE | 4.034 NEAR | 0.347 AGREE | 3.862 NEAR | 0.593 AGREE | 3.724 NEAR |  /  /  /  |
| lit_headlight_coloured | 0.491 AGREE | 1.454 AGREE | 0.706 AGREE | 1.347 AGREE | 0.798 AGREE | 1.3 AGREE |  /  /  /  |
| lit_ifs_smooth | 0.782 AGREE | 2.396 NEAR | 0.004 AGREE | 2.432 NEAR | 0.781 AGREE | 2.395 NEAR |  /  /  /  |
| lit_physical_direct | 8.848 FAR | 9.877 FAR | 4.923 NEAR | 1.396 AGREE | 4.167 NEAR | 5.097 NEAR |  /  /  /  |
| lit_point_attenuation | 0.401 AGREE | 1.638 AGREE | 0.403 AGREE | 1.587 AGREE | 0.516 AGREE | 1.446 AGREE |  /  /  /  |
| lit_spot_cone | 1.467 AGREE | 5.14 NEAR | 0.011 AGREE | 4.236 NEAR | 1.466 AGREE | 5.142 NEAR |  /  /  /  |
| lit_texture_pixel | 0.228 AGREE | 22.184 FAR | 0.002 AGREE | 22.164 FAR | 0.228 AGREE | 22.184 FAR |  /  /  /  |
| lit_transform_nest | 0.565 AGREE | 1.892 AGREE | 0.003 AGREE | 1.866 AGREE | 0.564 AGREE | 1.893 AGREE |  /  /  /  |
| lit_transparency | 0.483 AGREE | 1.194 AGREE | 0.566 AGREE | 1.223 AGREE | 0.649 AGREE | 0.917 AGREE |  /  /  /  |

| pair | AGREE | NEAR | FAR |
|---|--:|--:|--:|
| three|wgpu | 10 | 1 | 1 |
| three|x3dcpp | 5 | 5 | 2 |
| three|xite | 10 | 2 | 0 |
| wgpu|x3dcpp | 8 | 3 | 1 |
| wgpu|xite | 11 | 1 | 0 |
| x3dcpp|xite | 7 | 4 | 1 |
