# Median distance to the other engines (object-pixel MAE, 0-255); **bold** = the outlier (largest median, and above 8)

| scene | three | wgpu | x3dcpp | xite |
|---|--:|--:|--:|--:|
| lit_dir_diffuse_colour | 0.7 | 0.7 | 1.96 | 0.68 |
| lit_dir_specular | 3.1 | 1.26 | 1.26 | 1.02 |
| lit_emissive_ambient | 0.25 | 0.3 | 1.22 | 0.3 |
| lit_fog_linear | 0.93 | 0.93 | 3.86 | 0.59 |
| lit_headlight_coloured | 0.71 | 0.8 | 1.35 | 0.8 |
| lit_ifs_smooth | 0.78 | 0.78 | 2.4 | 0.78 |
| lit_physical_direct | **8.85** | 4.17 | 5.1 | 4.92 |
| lit_point_attenuation | 0.4 | 0.52 | 1.59 | 0.52 |
| lit_spot_cone | 1.47 | 1.47 | 5.14 | 1.47 |
| lit_texture_pixel | 0.23 | 0.23 | **22.18** | 0.23 |
| lit_transform_nest | 0.56 | 0.56 | 1.89 | 0.56 |
| lit_transparency | 0.57 | 0.65 | 1.19 | 0.65 |

| outlier count (scenes) | three: 1 | wgpu: 0 | x3dcpp: 1 | xite: 0 |
