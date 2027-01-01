#!/bin/bash
# Compile the patched sources before building the Windows cross toolchain.
set -euo pipefail

root=$(pwd)
prefix="$root/compat/install"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
export LD_LIBRARY_PATH="$prefix/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

for project in ffmpeg mpv; do
    for patch in "$root/$project-patches/"*.patch; do
        git -C "compat/$project" am --3way "$patch"
    done
done

# mpv requires a newer libplacebo than the runner's distribution may provide.
git -C compat/libplacebo submodule update --init --depth 1 3rdparty/fast_float
meson setup compat/placebo-build compat/libplacebo --prefix="$prefix" --libdir=lib \
    --auto-features=disabled --buildtype=release -Ddefault_library=shared -Ddemos=false
meson compile -C compat/placebo-build
meson install -C compat/placebo-build

# Build the libraries and changed audio filters. The Windows job retains the
# complete codec, device, network and renderer configuration.
(
    cd compat/ffmpeg
    ./configure --prefix="$prefix" --libdir="$prefix/lib" \
        --disable-static --enable-shared --disable-programs --disable-doc \
        --disable-autodetect --disable-x86asm --disable-everything --enable-libmysofa \
        --enable-filter=abuffer,abuffersink,aecho,aformat,alimiter,anull,aresample,bass,treble,equalizer,dynaudnorm,silenceremove,sofalizer,stereotools,volume \
        --enable-decoder=pcm_s16le,pcm_s32le,pcm_f32le \
        --enable-encoder=pcm_s16le,pcm_s32le,pcm_f32le \
        --enable-demuxer=wav --enable-muxer=wav --enable-protocol=file
    make -j"$(nproc)"
    make install
)
python -c "import base64,gzip,pathlib; pathlib.Path('compat/hrtf.sofa').write_bytes(gzip.decompress(base64.b64decode(pathlib.Path('scripts/tests/hrtf.sofa.gz.base64').read_bytes())))"
"$prefix/native-tests/history_reset" compat/hrtf.sofa

meson setup compat/mpv-build compat/mpv --prefix="$prefix" --libdir=lib \
    --auto-features=disabled --buildtype=release -Dcplayer=false -Dlibmpv=true -Dgl=disabled
meson compile -C compat/mpv-build
