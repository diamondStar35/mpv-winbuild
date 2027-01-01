#!/bin/bash
set -e
set -x

main() {
    gitdir=$(pwd)
    clang_root=$(pwd)/clang_root
    buildroot=$(pwd)
    srcdir=$(pwd)/src_packages
    local target=$1
    compiler=$2
    simple_package=$3

    prepare
    if [ "$target" == "32" ]; then
        package "32" 
    elif [ "$target" == "64" ]; then
        package "64"
    elif [ "$target" == "64-v2" ]; then
        package "64-v2"
    elif [ "$target" == "64-v3" ]; then
        package "64-v3"
    elif [ "$target" == "aarch64" ]; then
        package "aarch64"
    elif [ "$target" == "all-64" ]; then
        package "64"
        package "64-v2"
        package "64-v3"
        package "aarch64"
    elif [ "$target" == "all" ]; then
        package "32"
        package "64"
        package "64-v2"
        package "64-v3"
        package "aarch64"
    else
        echo "Unknown target: $target"
        exit 1
    fi
    rm -rf ./release/mpv-packaging-master
}

package() {
    local bit=$1
    if [ $bit == "32" ]; then
        local arch="i686"
    elif [ $bit == "64" ]; then
        local arch="x86_64"
    elif [ $bit == "64-v2" ]; then
        local arch="x86_64"
        local gcc_arch="-DGCC_ARCH=x86-64-v2"
        local x86_64_level="-v2"
    elif [ $bit == "64-v3" ]; then
        local arch="x86_64"
        local gcc_arch="-DGCC_ARCH=x86-64-v3"
        local x86_64_level="-v3"
    elif [ $bit == "aarch64" ]; then
        local arch="aarch64"
    fi

    build $bit $arch $gcc_arch
    zip $bit $arch $x86_64_level
    sudo rm -rf $buildroot/build$bit/mpv-*
    sudo chmod -R a+rwx $buildroot/build$bit
}

build() {
    local bit=$1
    local arch=$2
    local gcc_arch=$3
    
    if [ "$compiler" == "clang" ]; then
        clang_option=(-DCMAKE_INSTALL_PREFIX=$clang_root -DMINGW_INSTALL_PREFIX=$buildroot/build$bit/install/$arch-w64-mingw32 -DCLANG_PACKAGES_LTO=ON)
    fi
    test "$bit" = "64-v2"
    test "$compiler" = "clang"
    test -x "$clang_root/bin/clang"
    local prefix="$buildroot/build$bit/install/$arch-w64-mingw32"
    test -f "$prefix/lib/libavfilter.dll.a"

    # Reuse the exact installed dependencies and configure command from the
    # validated release. Do not re-enter their ExternalProject patch steps.
    git -C "$srcdir/mpv" am --abort 2>/dev/null || true
    git -C "$srcdir/mpv" reset --hard 26d96d4092fd89037b14eb8cf6d873bda23e0a05
    "$buildroot/build$bit/exec" git -C "$srcdir/mpv" am --3way "$gitdir"/packages/mpv-*.patch
    local stamp="$buildroot/build$bit/packages/mpv-prefix/src/mpv-stamp"
    cmake -P "$stamp/mpv-configure-.cmake"
    cmake -P "$stamp/mpv-build-.cmake"
    local library
    library=$(find "$buildroot/build$bit/packages/mpv-prefix" -name libmpv-2.dll -print -quit)
    test -n "$library"
    "$buildroot/build$bit/exec" "$arch-w64-mingw32-strip" --strip-debug "$library"
    local revision
    revision=$(git -C "$srcdir/mpv" rev-parse --short=10 HEAD)
    local package_dir="$buildroot/build$bit/mpv-dev-gpl-shared-$arch-v2-$(date +%Y%m%d)-git-$revision"
    mkdir -p "$package_dir/include/mpv"
    cp "$library" "$(dirname "$library")/libmpv.dll.a" "$prefix/bin/ffmpeg.exe" "$package_dir/"
    cp "$prefix/bin/"av*.dll "$prefix/bin/"sw*.dll "$package_dir/"
    cp "$srcdir/mpv/include/mpv/"*.h "$package_dir/include/mpv/"

}

zip() {
    local bit=$1
    local arch=$2
    local x86_64_level=$3

    mv $buildroot/build$bit/mpv-* $gitdir/release
    if [ "$simple_package" != "true" ]; then
        cd $gitdir/release/mpv-packaging-master
        cp -r ./mpv-root/* ../mpv-$arch$x86_64_level*
    fi
    cd $gitdir/release
    for dir in ./mpv*$arch$x86_64_level*; do
        if [ -d $dir ]; then
            7z a -m0=lzma2 -mx=9 -ms=on $dir.7z $dir/* -x!*.7z
            rm -rf $dir
        fi
    done
    cd ..
}

download_mpv_package() {
    local package_url="https://codeload.github.com/zhongfly/mpv-packaging/zip/master"
    if [ -e mpv-packaging.zip ]; then
        echo "Package exists. Check if it is newer.."
        remote_commit=$(git ls-remote https://github.com/zhongfly/mpv-packaging.git master | awk '{print $1;}')
        local_commit=$(unzip -z mpv-packaging.zip | tail +2)
        if [ "$remote_commit" != "$local_commit" ]; then
            wget -qO mpv-packaging.zip $package_url
        fi
    else
        wget -qO mpv-packaging.zip $package_url
    fi
    unzip -o mpv-packaging.zip
}

prepare() {
    mkdir -p ./release
    if [ "$simple_package" != "true" ]; then
        cd ./release
        download_mpv_package
        cd ./mpv-packaging-master
        cd ../..
    fi
}

while getopts t:c:s:e: flag
do
    case "${flag}" in
        t) target=${OPTARG};;
        c) compiler=${OPTARG};;
        s) simple_package=${OPTARG};;
        e) extra_option=${OPTARG};;
    esac
done

main "${target:-all-64}" "${compiler:-gcc}" "${simple_package:-false}"
