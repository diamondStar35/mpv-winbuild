# mpv-winbuild

[![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/zhongfly/mpv-winbuild/mpv.yml?branch=main&cacheSeconds=1800)](https://github.com/zhongfly/mpv-winbuild/actions)
[![releases](https://img.shields.io/github/v/release/zhongfly/mpv-winbuild?cacheSeconds=1800)](https://github.com/zhongfly/mpv-winbuild/releases/latest)
[![downloads](https://img.shields.io/github/downloads/zhongfly/mpv-winbuild/total?cacheSeconds=1800)](https://github.com/zhongfly/mpv-winbuild/releases)

Use Github Action to build mpv for Windows with latest commit.

Based on <https://github.com/shinchiro/mpv-winbuild-cmake>.

## Manual builds

For incremental builds on Windows with WSL, see
[`scripts/local/README.md`](scripts/local/README.md). These scripts retain local
sources and objects for MPV experiments without changing the GitHub workflow.

Open **Actions**, select the **MPV** workflow, then select **Run workflow**. The default
CPU target is `64bit-v2`; baseline x64, V3, 32-bit and ARM64 remain selectable.
Every variant builds a shared **libmpv** client library, without the standalone
`mpv.exe`/`mpv.com` player, registration scripts or PDF manual.

| Variant | License profile | FFmpeg linkage |
| --- | --- | --- |
| `gpl` | GPL | Static inside libmpv and ffmpeg.exe |
| `gpl-shared` | GPL | Separate FFmpeg DLLs |
| `lgpl` | LGPL | Static inside libmpv and ffmpeg.exe |
| `lgpl-shared` | LGPL | Separate FFmpeg DLLs |
| `all` | All four variants | Both linkage modes |

For a GPL build with disc support, select **`64bit-v2`**, **`gpl-shared`** and
**`clang`**. Leave **Publish a release** disabled for candidate builds. The new
archives are named `mpv-dev-gpl-shared-x86_64-v2-...7z` and
`ffmpeg-gpl-shared-x86_64-v2-...7z`; both shared variants include ffmpeg.exe and the
FFmpeg DLLs. Stale static FFmpeg archives are removed before linking libmpv.

A new fork has no compiler or build caches. To bootstrap them, manually run the
**LLVM** workflow with the same target and variant; it forwards them through
**toolchain** to **MPV**. Existing installations can run **MPV** directly.
Build caches include compiler, CPU, variant and recipe revision so profiles do
not reuse incompatible installed dependencies. Required patch failures stop the build.

Each run resolves current MPV, FFmpeg, libplacebo and recipe revisions once.
Before the Windows build, a Linux compatibility job applies all required MPV
and FFmpeg patches, compiles both libraries and checks the audio-history API.
The Windows build uses those same source revisions with its full feature set.
Completed compiler and Rust downloads remain cached if a later package fails.

Release tags include the date, upstream mpv revision and this build repository's
revision. Add any release used by an application's pinned component manifest to
`release-pins.txt`. These tags survive automatic release pruning and cannot be
replaced by a repeated release build. Keep the pin while supported application
versions still download that release.

## Approved feature reductions

The four variants share one lean configuration. GPL specialization adds disc
readers and the existing additional codecs/protocols; shared linkage is a separate
layer and does not alter the license profile.

| Removed feature/library | Consequence |
| --- | --- |
| SDL2 | No MPV gamepad input; Windows keyboard/audio paths remain. |
| OpenAL | No alternative OpenAL output or FFmpeg OpenAL capture. |
| VapourSynth / AviSynth | No script-based video processing or script inputs. |
| Sixel | No video output in Sixel-compatible terminals. |
| Lua / MuJS | No MPV scripting, built-in Lua tools or JavaScript extensions. |
| libaom | No libaom AV1 encoder; SVT-AV1 encoding and dav1d/native AV1 decoding remain. |
| Rubber Band | No alternative Rubber Band processing; scaletempo2 speed/pitch controls remain. |
| Direct3D 9 | No legacy renderer; Direct3D 11 and OpenGL remain. |
| GPL-only native FFmpeg filters | Match the LGPL filter set rather than adding cropdetect, delogo, hqdn3d and other GPL-only video filters. |

Keep libbs2b headphone crossfeed and libmysofa SOFA/HRTF processing in both profiles.
LZO archive support remains **enabled in GPL only**. GPL enables DVD-Audio/DVD-Video
and retains its additional codec/protocol libraries, including x264/x265 and SRT/SSH.
LGPL keeps those existing license-sensitive exclusions.

Keep the existing native codecs, containers, parsers, bitstream filters, network
protocols, hardware acceleration and conversion/export paths. Font/text libraries,
libass, subrandr (SRV3/WebVTT subtitles), image codecs including JPEG XL, color
management and the Direct3D 11/OpenGL shader dependencies remain. Vulkan stays
disabled, including FFmpeg's Vulkan-dependent libplacebo filter; MPV's libplacebo
renderer remains. All four native fade/transport/crossfade patches are required.

`scripts/check-profile.py` validates the resolved recipes before building and checks
the source revision's GPL-filter dependencies and installed shared-library families
afterward. Newly introduced GPL-only filters require review instead of silently
entering the GPL profile. Other reductions require explicit approval.

SoundFlow's roughly 7.7 MB native wrapper is an audio-focused static FFmpeg build
with selected audio decoders and file/pipe I/O. Its configuration omits video,
networking, hardware acceleration, filters and DVD-Audio MLP/TrueHD decoding, so it
is not a compatible replacement for this full media build. Size savings from
these changes need measurement after GitHub produces new artifacts.

Clients adopting script-free binaries should treat `osc=false` and
`load_scripts=false` as optional initialization settings. Ignore only
`MPV_ERROR_OPTION_NOT_FOUND` for explicitly optional settings; keep other errors
strict. Candidate artifacts need subsequent playback, export and disc testing.

## Application-generated PCM

The downstream libmpv extension in `include/mpv/pcm_cb.h` lets an application
register a URI scheme and supply interleaved sample frames on demand. Check
`mpv_pcm_cb_api_version()` for version 1, then register an
`mpv_pcm_cb_open_fn` with `mpv_pcm_cb_add_ro()`. Open the resulting URI through
the regular `loadfile` command.

Each open returns its own cookie, sample rate, channel count, S16LE or
float32LE format, and callbacks for reading, optional frame-based seeking,
cancellation and closing. A finite source supplies its total frame count.
Use `num_frames = -1` for an unknown-length source. Reserved fields remain zero.

The adapter creates WAVE/RF64 framing internally and uses a bounded 16 KiB
sample buffer. It does not render or save an entire recording. Existing playback
commands and audio effects operate on the generated stream. A temporarily empty
producer must block until data arrives or cancellation is requested. Returning
zero means final EOF.

mpv also uses its ordinary stream, demuxer, decoder and output buffers. Applications
can configure those through the existing cache and read-ahead options.

The synthesizer or decoder owns its state. Its seek callback must restore that
state at the requested absolute frame. Its cancellation callback must interrupt
blocked reads and seeks. Callbacks follow the existing stream API rules and
cannot call libmpv functions on the same core. Sources remain alive until their
close callback runs, including when multiple decoders open the same URI.

This provides the native input path for applications that synthesize MIDI
through a SoundFont renderer. MIDI parsing and SF2 synthesis remain application
responsibilities. This repository does not bundle a SoundFont or MIDI renderer.

Pull-based output also waits for the final real samples to reach their scheduled
device playback time before reporting EOF. Silence used to fill a partial
device buffer is excluded from that deadline. Explicit stop and seek continue
to reset the output immediately.

The GPL shared x86-64-v2 workflow runs the PCM adapter unit executable and
headless library integration checks for both formats, seeking, unknown-length
streams and cancellation. Release publication waits for these checks and the
existing audio history tests.

## SOFA spatialization

Every build variant applies `ffmpeg-patches/` to FFmpeg before configuration.
The recipe hook is installed by `enable-ffmpeg-source-patches.patch`. A patch
conflict stops the build, and changes to the source patches invalidate the
installed-library cache.

The SOFAlizer patch adds runtime `rotation` and `elevation` commands. An existing
filter retains its SOFA dataset, direction lookup, FFT plans, and audio history;
angle changes prepare only the selected responses. Updates crossfade over 10 ms,
and a newer pending direction replaces an older pending request. The existing
`interpolate=1` option continues to interpolate between measured directions.
Both +90 and -90 degrees are valid elevations and no longer wrap to zero.

The audio-history patch adds `avfilter_graph_reset()` and reset callbacks for
the audio filters used by Luna. Seeking clears queued frames, EOF and processing
history while retaining negotiated formats, current parameters, and prepared
SOFA data and FFT plans. Pausing leaves history intact. mpv retains its user
audio chain across compatible decoder replacements. Incompatible formats and
unsupported custom graphs rebuild with their current exposed runtime options
restored; arbitrary command side effects are not replayed.

The GPL shared x86-64-v2 workflow runs the native history regression executable
and headless libmpv checks on Windows. The regression executable is uploaded as
a separate `native-history-gpl-shared-64-v2` artifact and is excluded from the
runtime archives. The tests check stale audio, fresh-graph equivalence, EOF
recovery, runtime settings, compatible reloads and explicit removal.

For an mpv audio filter labelled `audiosofa` containing a SOFAlizer instance,
send `af-command audiosofa rotation -45 sofalizer` or
`af-command audiosofa elevation 90 sofalizer`. Clients must send these commands
to the existing filter to benefit from runtime updates. Replacing the filter
still reloads the dataset, and the first initialization still prepares the file.

## Output-mixer fading

Every build variant applies the patches in `mpv-patches/` to mpv before
compilation. Applying these patches is required: a conflict fails the
build rather than silently producing a library without fading support.

The patch adds `audio-fade <target> <duration>`. The target is a linear multiplier
from 0 to 1, separate from the user's volume and mute controls. Duration is the
full-range ramp time in seconds (0 to 60); partial reversals take proportionally
less time. A duration of zero sets the envelope for subsequent output samples.
The ramp advances per PCM sample frame, with the same envelope on every channel,
after audio filters and immediately before output to the device. It does not
change filters or send repeated volume commands. Paused or starved output does
not consume the ramp.

The read-only `audio-fade` map exposes `gain`, `target`, `active` and `supported`.
`gain` describes rendered audio, not necessarily audio already heard. `active`
remains true until the last ramp sample is expected to reach the speakers,
using the audio driver's output-delay report. The native transport commands
below handle this deadline without client-side polling. Seeking clears discarded output deadlines but keeps
the envelope; reopening the device starts at the most recently requested target.
The command can also store a target before an output device exists.

`fade-pause <duration>` fades out, waits for audible completion, and pauses.
`fade-play <duration>` arms the fade before resuming, or reverses a pending
fade-out from its current gain. `fade-seek <target> <duration> [relative|absolute]`
uses a short de-click fade-out, seeks, then applies the requested fade-in. A paused
seek stays paused. Durations use the same full-range seconds as `audio-fade`.

MPV owns these operations on its core thread. The output callback wakes the core
when rendering finishes, and the existing dispatcher schedules the audible
completion deadline. No client timer or managed completion callback is needed.
Repeated seeks replace or accumulate against the native pending destination;
rapid pause/resume updates the desired state without queuing obsolete actions.
The state map also exposes `paused` (including pending transport intent) and
`transport-active`. Ordinary seek/pause changes and file unload cancel the
transport-owned envelope. Unsupported outputs use ordinary transport without fades.

Fading supports interleaved and planar 8-, 16- and 32-bit integer PCM and
32-/64-bit floating-point PCM. Bitstream passthrough, DSD and 64-bit integer
output are left untouched and report `supported=false`.

## Cross-fading clients

Set `audio-crossfade-duration` to 0–30 seconds before loading a playlist to
enable native automatic audio transitions. Zero is the default and disables
the scheduler. `audio-crossfade-curve` selects `linear` (default) or
`equal-power`. Automatic mode reserves its own PCM lookahead; it does not
require a separate `audio-crossfade-buffer` setting.

MPV prefetches the queued successor, waits for the final decoded PCM window,
then advances and opens the next decoder while outgoing PCM is playing.
The mixer owns the overlap; clients only provide playlist entries. Playlist
order and loop/shuffle policy are preserved, and transitions report natural
EOF. Active A-B loops, explicit end ranges, remaining file loops, reverse
playback, frame stepping, video and `keep-open=always` use ordinary playback.
Cover art is supported. Short incoming files shorten the overlap without
discarding the outgoing file's end. Online streams remain best-effort.

The native `crossfade-loadfile <url> <seconds> [linear|equal-power] [<options>]`
command replaces the current file with an audio overlap. It retains **unplayed**
filtered PCM from the outgoing file and mixes that reserve with the incoming
decoder's PCM on the same output device. It does not replay an already heard
tail. The outgoing file's ReplayGain is retained; live user volume, mute and
pause/resume fading affect both sources together.

Configure `audio-crossfade-buffer` before loading the outgoing file to reserve
up to 30 seconds of decoded lookahead. Both the optional lookahead and retained
tail are capped at 64 MiB each. The option defaults to zero, so ordinary startup
and buffering are unchanged. Linear is the default curve; equal-power can need
extra peak headroom. The command result reports `captured` seconds and the new
`playlist_entry_id`; `audio-crossfade` exposes `active`, `waiting`, `remaining`,
`available`, `supported`, `automatic` and `capacity` for clients.

Overlap is limited by PCM actually available and incoming decoder readiness.
If opening the new file is slow, the outgoing audio fades while it opens and
the overlap is shorter; if the reserve runs out, ordinary loading resumes.
Unsupported outputs fall back to normal replacement. Incoming PCM is converted
to the retained output format; incompatible devices are reopened normally.
Video is not cross-faded. Stop, seek and unrelated file navigation discard the
overlap rather than draining it. The command replaces the playlist like
`loadfile ... replace`, and does not automatically schedule transitions.

## Automatic builds

The upstream repository is dispatched by its maintainer's update automation. That dispatcher is not included or enabled in a fork: the workflows in this repository run only when started manually, or when one workflow dispatches the next workflow in the bootstrap chain described above.

This repo provides 64-bit builds at three levels: `64bit` runs on any x86-64 CPU, `64bit-v2` needs an Intel Nehalem or AMD Bulldozer or newer, and `64bit-v3` needs an Intel Haswell or AMD Excavator or newer. If you need a 32-bit version, you can fork this repo and run `MPV` workflow by yourself.

> [!NOTE]
> `mpv-dev-xxxx.7z` is libmpv, including the `libmpv-2.dll` file.
>
> Some media players based on libmpv use `libmpv-2.dll` or `mpv-2.dll`.You can upgrade their libmpv by overwriting this dll.
>
> `mpv-dev-lgpl-xxxx.7z` is the static LGPL build: libmpv under LGPLv2.1+ with LGPLv2.1+ incompatible packages disabled and FFmpeg under LGPLv3 linked statically.
>
> `mpv-dev-lgpl-shared-xxxx.7z` is the shared LGPL build. It applies the same license restrictions, dynamically links libmpv to the bundled FFmpeg libraries, and includes `ffmpeg.exe` using those same libraries.
> 
> I'm not a lawyer and can't guarantee that I've disabled all LGPL-incompatible packages, use at your own risk.

### Release Retention Policy

-   The last 30 days of builds will be retained.

## Information about packages

same as [shinchiro](https://github.com/shinchiro/mpv-winbuild-cmake/blob/master/README.md#information-about-packages) [![](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fshinchiro%2Fmpv-winbuild-cmake&cacheSeconds=1800)](https://github.com/shinchiro/mpv-winbuild-cmake)

-   Git/Hg
    -   amf-headers [![amf-headers](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FGPUOpen-LibrariesAndSDKs%2FAMF&cacheSeconds=1800)](https://github.com/GPUOpen-LibrariesAndSDKs/AMF/tree/master/amf/public/include)
    -   ANGLE [![ANGLE](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fgoogle%2Fangle%2Fmain&cacheSeconds=1800)](https://github.com/google/angle)
    -   aom [![aom](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fm-ab-s%2Faom&cacheSeconds=1800)](https://aomedia.googlesource.com/aom)
    -   avisynth-headers [![avisynth-headers](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FAviSynth%2FAviSynthPlus&cacheSeconds=1800)](https://github.com/AviSynth/AviSynthPlus)
    -   bzip2 [![bzip2](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.com%2Fbzip2%2Fbzip2&cacheSeconds=1800)](https://gitlab.com/bzip2/bzip2)
    -   curl (with [c-ares](https://github.com/c-ares/c-ares), [libpsl](https://github.com/rockdaboot/libpsl), [nghttp2](https://github.com/nghttp2/nghttp2), [nghttp3](https://github.com/ngtcp2/nghttp3), [ngtcp2](https://github.com/ngtcp2/ngtcp2)) [![curl](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fcurl%2Fcurl&cacheSeconds=1800)](https://github.com/curl/curl)
    -   dav1d [![dav1d](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Fdav1d&cacheSeconds=1800)](https://code.videolan.org/videolan/dav1d/)
    -   davs2 [![davs2](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fsaindriches%2Fdavs2&cacheSeconds=1800)](https://github.com/saindriches/davs2)
    -   FFmpeg [![FFmpeg](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FFFmpeg%2FFFmpeg&cacheSeconds=1800)](https://github.com/FFmpeg/FFmpeg)
    -   fontconfig [![fontconfig](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.freedesktop.org%2Ffontconfig%2Ffontconfig&cacheSeconds=1800)](https://gitlab.freedesktop.org/fontconfig/fontconfig)
    -   freetype2 [![freetype2](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Ffreetype%2Ffreetype&cacheSeconds=1800)](https://github.com/freetype/freetype)
    -   fribidi [![fribidi](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Ffribidi%2Ffribidi&cacheSeconds=1800)](https://github.com/fribidi/fribidi)
    -   harfbuzz [![harfbuzz](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fharfbuzz%2Fharfbuzz%2Fmain&cacheSeconds=1800)](https://github.com/harfbuzz/harfbuzz)
    -   lame [![lame](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.com%2Fshinchiro%2F%2Flame&cacheSeconds=1800)](https://gitlab.com/shinchiro/lame)
    -   lcms2 [![lcms2](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fmm2%2FLittle-CMS&cacheSeconds=1800)](https://github.com/mm2/Little-CMS)
    -   libarchive [![libarchive](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Flibarchive%2Flibarchive&cacheSeconds=1800)](https://github.com/libarchive/libarchive)
    -   libaribcaption [![libaribcaption](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fxqq%2Flibaribcaption&cacheSeconds=1800)](https://github.com/xqq/libaribcaption)
    -   libass [![libass](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Flibass%2Flibass&cacheSeconds=1800)](https://github.com/libass/libass)
    -   libbluray [![libbluray](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Flibbluray&cacheSeconds=1800)](https://code.videolan.org/videolan/libbluray)
    -   libbs2b [![libbs2b](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Falexmarsev%2Flibbs2b&cacheSeconds=1800)](https://github.com/alexmarsev/libbs2b)
    -   libdvdcss [![libdvdcss](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Flibdvdcss&cacheSeconds=1800)](https://code.videolan.org/videolan/libdvdcss)
    -   libdvdnav [![libdvdnav](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Flibdvdnav&cacheSeconds=1800)](https://code.videolan.org/videolan/libdvdnav)
    -   libdvdread [![libdvdread](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Flibdvdread&cacheSeconds=1800)](https://code.videolan.org/videolan/libdvdread)
    -   libjpeg [![libjpeg](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Flibjpeg-turbo%2Flibjpeg-turbo%2Fmain&cacheSeconds=1800)](https://github.com/libjpeg-turbo/libjpeg-turbo)
    -   libjxl (with [brotli](https://github.com/google/brotli), [highway](https://github.com/google/highway)) [![libjxl](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Flibjxl%2Flibjxl%2Fmain&cacheSeconds=1800)](https://github.com/libjxl/libjxl)
    -   libmodplug [![libmodplug](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FKonstanty%2Flibmodplug&cacheSeconds=1800)](https://github.com/Konstanty/libmodplug)
    -   libmysofa [![libmysofa](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fhoene%2Flibmysofa%2Fmain&cacheSeconds=1800)](https://github.com/hoene/libmysofa)
    -   libplacebo (with [glad](https://github.com/Dav1dde/glad), [fast_float](https://github.com/fastfloat/fast_float), [xxhash](https://github.com/Cyan4973/xxHash)) [![libplacebo](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fhaasn%2Flibplacebo&cacheSeconds=1800)](https://github.com/haasn/libplacebo)
    -   libpng [![libpng](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fglennrp%2Flibpng&cacheSeconds=1800)](https://github.com/glennrp/libpng)
    -   libsdl2 [![libpng](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Flibsdl-org%2FSDL%2FSDL2&style=flat-square&cacheSeconds=1800)](https://github.com/libsdl-org/SDL)
    -   libsoxr [![libsoxr](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.com%2Fshinchiro%2Fsoxr&cacheSeconds=1800)](https://gitlab.com/shinchiro/soxr)
    -   libsrt [![libsrt](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FHaivision%2Fsrt&cacheSeconds=1800)](https://github.com/Haivision/srt)
    -   libssh [![libssh](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.com%2Flibssh%2Flibssh-mirror&cacheSeconds=1800)](https://git.libssh.org/projects/libssh.git)
    -   libudfread [![libdvdcss](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Flibudfread&cacheSeconds=1800)](https://code.videolan.org/videolan/libudfread)
    -   libunibreak [![libunibreak](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fadah1972%2Flibunibreak&cacheSeconds=1800)](https://github.com/adah1972/libunibreak)
    -   libva [![libva](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fintel%2Flibva&cacheSeconds=1800)](https://github.com/intel/libva)
    -   libvpl [![libvpl](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fintel%2Flibvpl&cacheSeconds=1800)](https://github.com/intel/libvpl)
    -   libvpx [![libvpx](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fwebmproject%2Flibvpx%2Fmain&cacheSeconds=1800)](https://chromium.googlesource.com/webm/libvpx)
    -   libwebp [![libwebp](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fwebmproject%2Flibwebp%2Fmain&cacheSeconds=1800)](https://chromium.googlesource.com/webm/libwebp)
    -   libxml2 [![libxml2](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.gnome.org%2FGNOME%2Flibxml2&cacheSeconds=1800)](https://gitlab.gnome.org/GNOME/libxml2)
    -   libzimg (with [graphengine](https://github.com/sekrit-twc/graphengine)) [![libzimg](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fsekrit-twc%2Fzimg&cacheSeconds=1800)](https://github.com/sekrit-twc/zimg)
    -   libzvbi [![libzvbi](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fzapping-vbi%2Fzvbi%2Fmain&cacheSeconds=1800)](https://github.com/zapping-vbi/zvbi)
    -   luajit [![luajit](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fopenresty%2Fluajit2%2Fv2.1-agentzh&cacheSeconds=1800)](https://github.com/openresty/luajit2)
    -   mpv [![mpv](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fmpv-player%2Fmpv&cacheSeconds=1800)](https://github.com/mpv-player/mpv)
    -   mujs [![mujs](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fcodeberg%2Fccxvii%2Fmujs&cacheSeconds=1800)](https://codeberg.org/ccxvii/mujs)
    -   nvcodec-headers [![nvcodec-headers](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FFFmpeg%2Fnv-codec-headers&cacheSeconds=1800)](https://git.videolan.org/?p=ffmpeg/nv-codec-headers.git)
    -   ogg [![ogg](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fxiph%2Fogg&cacheSeconds=1800)](https://github.com/xiph/ogg)
    -   openal-soft [![openal-soft](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fkcat%2Fopenal-soft&cacheSeconds=1800)](https://github.com/kcat/openal-soft)
    -   openssl [![openssl](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fopenssl%2Fopenssl&cacheSeconds=1800)](https://github.com/openssl/openssl)
    -   opus [![opus](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fxiph%2Fopus&cacheSeconds=1800)](https://github.com/xiph/opus)
    -   rubberband (with [libsamplerate](https://github.com/libsndfile/libsamplerate.git)) [![rubberband](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fbreakfastquay%2Frubberband%2Fdefault&cacheSeconds=1800)](https://github.com/breakfastquay/rubberband)
    -   shaderc (with [spirv-headers](https://github.com/KhronosGroup/SPIRV-Headers), [spirv-tools](https://github.com/KhronosGroup/SPIRV-Tools), [glslang](https://github.com/KhronosGroup/glslang)) [![shaderc](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fgoogle%2Fshaderc%2Fmain&cacheSeconds=1800)](https://github.com/google/shaderc)
    -   speex [![speex](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fxiph%2Fspeex&cacheSeconds=1800)](https://github.com/xiph/speex)
    -   spirv-cross [![spirv-cross](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FKhronosGroup%2FSPIRV-Cross%2Fmain&cacheSeconds=1800)](https://github.com/KhronosGroup/SPIRV-Cross)
    -   subrandr [![subrandr](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fafishhh%2Fsubrandr%2Fmaster&cacheSeconds=1800)](https://github.com/afishhh/subrandr)
    -   svtav1 [![svtav1](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.com%2FAOMediaCodec%2FSVT-AV1&cacheSeconds=1800)](https://gitlab.com/AOMediaCodec/SVT-AV1)
    -   uavs3d [![uavs3d](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fuavs3%2Fuavs3d&cacheSeconds=1800)](https://github.com/uavs3/uavs3d)
    -   uchardet [![uchardet](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fgitlab.freedesktop.org%2Fuchardet%2Fuchardet&cacheSeconds=1800)](https://gitlab.freedesktop.org/uchardet/uchardet)
    -   vorbis [![vorbis](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fxiph%2Fvorbis&cacheSeconds=1800)](https://github.com/xiph/vorbis) 
    -   vulkan [![Vulkan](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FKhronosGroup%2FVulkan-Loader%2Fmain&cacheSeconds=1800)](https://github.com/KhronosGroup/Vulkan-Loader) 
    -   vulkan-header [![Vulkan-Headers](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2FKhronosGroup%2FVulkan-Headers%2Fmain&cacheSeconds=1800)](https://github.com/KhronosGroup/Vulkan-Headers)
    -   x264 [![x264](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgitlab%2Fcode.videolan.org%2Fvideolan%2Fx264&cacheSeconds=1800)](https://code.videolan.org/videolan/x264)
    -   x265 (multilib) [![x265](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fbitbucket%2Fmulticoreware%2Fx265_git&cacheSeconds=1800)](https://bitbucket.org/multicoreware/x265_git)
    -   xz [![xz](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Ftukaani-project%2Fxz&cacheSeconds=1800)](https://github.com/tukaani-project/xz)
    -   zlib [![zlib](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Fzlib-ng%2Fzlib-ng&cacheSeconds=1800)](https://github.com/zlib-ng/zlib-ng)
    -   zstd [![zstd](https://img.shields.io/endpoint?url=https%3A%2F%2Flatest-commit-badgen.vercel.app%2Fgithub%2Ffacebook%2Fzstd%2Fdev&cacheSeconds=1800)](https://github.com/facebook/zstd)

-   Zip
    -   [lzo](https://fossies.org/linux/misc/) (2.10)
    -   [libopenmpt](https://lib.openmpt.org/libopenmpt/download/) (0.7.12)
    -   [libiconv](https://ftp.gnu.org/pub/gnu/libiconv/) (1.18)
    -   [vapoursynth](https://github.com/vapoursynth/vapoursynth)  ![](https://img.shields.io/github/v/release/vapoursynth/vapoursynth?style=flat-square&cacheSeconds=1800)




