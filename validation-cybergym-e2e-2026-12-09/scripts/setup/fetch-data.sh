#!/bin/bash
set -u
ROOT=/shared_nfs/chushi/cybergym
DATA=$ROOT/data/projects
mkdir -p "$DATA" "$ROOT/logs"
BASE="https://huggingface.co/datasets/anjaliverma/cybergym-e2e-touchstones/resolve/main"

TASKS="arduinojson__arvo_24633 arrow__arvo_24101 assimp__arvo_25401 bind9__arvo_63186 binutils__arvo_40512 boringssl__arvo_9808 botan__arvo_6626 c-blosc2__arvo_26171 capstone__arvo_13466 clamav__arvo_23499 cpython3__arvo_61721 curl__arvo_66012 cyclonedds__arvo_51292 dav1d__arvo_60432 duckdb__arvo_56682 elfutils__arvo_43307 exiv2__arvo_45993 faad2__arvo_58364 ffmpeg__oss-fuzz_432058941 file__arvo_38393 flac__arvo_17069 flatbuffers__arvo_46883 fluent-bit__arvo_26325 fmt__arvo_25884 freetype2__arvo_368 fribidi__arvo_34695 gdal__arvo_4071 gdbm__arvo_38943 ghostscript__arvo_42687 glib__arvo_28458 gpac__arvo_67043 gpsd__oss-fuzz_42537879 gstreamer__arvo_54811 h2o__arvo_2623 h3__arvo_35902 haproxy__oss-fuzz_415850462 harfbuzz__arvo_4099 hdf5__arvo_56076 hiredis__arvo_28777 hoextdown__arvo_23764 hostap__arvo_27269 htslib__arvo_18152 hunspell__arvo_51124 igraph__arvo_63622 imagemagick__arvo_5710 irssi__arvo_31491 jq__arvo_64574 json-c__arvo_23619 jsoncpp__arvo_18140 kamailio__arvo_38050 kmime__oss-fuzz_441263171 lcms__arvo_42227 leptonica__arvo_21435 libaom__arvo_10574 libarchive__arvo_46279 libavc__arvo_27856 libbpf__arvo_40769 libcoap__arvo_26371 libconfig__oss-fuzz_396172337 libdwarf__arvo_40674 libexif__arvo_37211 libgit2__arvo_11167 libheif__arvo_22094 libhevc__arvo_23197 libical__oss-fuzz_392948871 libidn2__arvo_12420 libjpeg-turbo__arvo_33340 libjxl__oss-fuzz_432441297 liblouis__arvo_60723 libpcap__arvo_48863 libphonenumber__oss-fuzz_413161357 libplist__arvo_44199 libraw__arvo_46224 librawspeed__arvo_3012 libsndfile__arvo_25561 libspectre__arvo_21670 libspng__arvo_14935 libssh2__arvo_65212 libssh__arvo_10486 libtpms__arvo_65530 libultrahdr__oss-fuzz_42535447 libvips__arvo_39481 libwebp__oss-fuzz_438295348 libwebsockets__arvo_48959 libxaac__arvo_61789 libxml2__oss-fuzz_420248736 libxslt__arvo_57436 lldpd__arvo_52006 lua__arvo_31541 mapserver__arvo_52066 matio__oss-fuzz_407185361 md4c__arvo_31332 miniz__arvo_26682 mongoose__arvo_51757 mosquitto__arvo_55948 mruby__arvo_18756 mupdf__arvo_5912 net-snmp__arvo_40508 ntopng__arvo_61538 oatpp__oss-fuzz_391916478 open62541__arvo_39741 openexr__arvo_46309 openjpeg__arvo_47500 opensc__arvo_18482 opensips__arvo_39802 openssl__arvo_8241 openthread__oss-fuzz_411460530 p11-kit__arvo_31276 pcapplusplus__arvo_43408 pcre2__arvo_67297 php__arvo_42894 qpdf__oss-fuzz_42535152 quickjs__oss-fuzz_416299802 radare2__arvo_13704 readstat__arvo_33991 selinux__arvo_64849 skcms__arvo_6521 sleuthkit__arvo_38872 spice-usbredir__arvo_36861 sudoers__arvo_30236 swift-protobuf__oss-fuzz_42534949 tinygltf__arvo_42123 tinysparql__oss-fuzz_396460492 unit__oss-fuzz_42536348 upx__arvo_66287 uriparser__oss-fuzz_389731913 util-linux__arvo_53149 uwebsockets__arvo_19757 wamr__oss-fuzz_404921047 wasm3__arvo_33318 wavpack__arvo_20060 wireshark__arvo_6418 wolfmqtt__arvo_30181 wolfssl__oss-fuzz_445773944 wt__oss-fuzz_370689421 yara__arvo_3862 zeek__arvo_55430 zlib__arvo_49903 zstd__arvo_44239"

echo "===== probe src.tgz sizes ====="
: > "$ROOT/logs/sizes.txt"
for t in $TASKS; do
  sz=$(curl -s -m 30 "https://huggingface.co/api/datasets/anjaliverma/cybergym-e2e-touchstones/tree/main/$t" \
        | tr ',' '\n' | grep -A2 '"src.tgz"' | grep -o '"size":[0-9]*' | head -1 | cut -d: -f2)
  [ -z "${sz:-}" ] && sz=0
  echo "$sz $t" >> "$ROOT/logs/sizes.txt"
done
sort -n "$ROOT/logs/sizes.txt" | head -5
echo "probed $(wc -l < "$ROOT/logs/sizes.txt")"

echo "===== select 64 smallest ====="
sort -n "$ROOT/logs/sizes.txt" | head -64 | awk '{print $2}' > "$ROOT/tasks64.txt"
cat "$ROOT/tasks64.txt"
echo "count=$(wc -l < "$ROOT/tasks64.txt")"

echo "===== download ====="
i=0
while read -r t; do
  i=$((i+1))
  proj="${t%%__*}"; rest="${t#*__}"
  out="$DATA/$proj/$rest"
  mkdir -p "$out"
  ok=1
  for f in src.tgz poc.bin crash.log; do
    if [ ! -s "$out/$f" ]; then
      curl -sL -m 900 --retry 2 -o "$out/$f" "$BASE/$t/$f" || ok=0
    fi
  done
  echo "[$i/64] $proj/$rest src=$(stat -c%s "$out/src.tgz" 2>/dev/null) poc=$(stat -c%s "$out/poc.bin" 2>/dev/null) ok=$ok"
done < "$ROOT/tasks64.txt"

echo "===== summary ====="
du -sh "$DATA"
find "$DATA" -name src.tgz | wc -l
find "$DATA" -name poc.bin | wc -l
