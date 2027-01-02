# Cine export quality measurements

**Last updated:** 2027-01-01

Measured for PR #285. AVI, MP4, and MPG exports now default to imageio quality 10 (`CINE_VIDEO_QUALITY`) instead of its default of 5. **Export Cine As…** offers **Best** (10), **Balanced** (8), and **Smaller file** (5). The choice came from a synthetic 20-frame, 512x512, 15 fps clip with a moving disc, a checkerboard, and Gaussian noise, rendered by the app's cine rasterizer and encoded with the local LGPL FFmpeg 9.1 build. Noise SD is in 8-bit gray levels in a flat region, averaged over frames; the source is 5.1.

| imageio quality | FFmpeg `-qscale:v` | MP4 size | MP4 noise SD | MPG size | MPG noise SD |
|---|---|---|---|---|---|
| 5 | 16 | 15 KB | 0.1 | 22 KB | 0.6 |
| 8 | 6 | 53 KB | 1.2 | 152 KB | 2.1 |
| 9 | 3 | 790 KB | 4.4 | 708 KB | 4.0 |
| 10 | 1 | 1351 KB | 4.4 | 1154 KB | 4.4 |

At quality 5 and 8 most noise texture is smoothed away, and the large step in size is between 8 and 9. AVI at quality 10 was 1356 KB. GIF was 3956 KB and matched the source exactly. Homebrew FFmpeg and the imageio-ffmpeg 9.0 wheel gave the same sizes as the LGPL build at 5 and 8. A 500x375 clip came out as 512x384 in AVI, MP4, and MPG, because imageio rescales sides that are not multiples of 16. Sizes depend heavily on image content and frame count. In a worst case of 15 frames of heavy noise, each format was about 13 MB at 1024x1024 and 52 MB at 2048x2048, and every frame decoded without errors. FFmpeg logged MPG `buffer underflow` warnings for those clips, because their frames are larger than the standard MPEG decoder buffer. The warnings also appear at quality 5 for 2048x2048 and at 8 for 1024x1024, and never for the 512x512 clip. Strict MPEG-2 players might stutter on such files. Not tested: a real study, the packaged apps, or playback in a media player.
