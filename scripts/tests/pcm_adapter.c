/* Exercise the production PCM adapter without an audio device or FFmpeg. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "mpv/client.h"
#undef MPV_EXPORT
#define MPV_EXPORT
#include "player/pcm_cb.c"

struct fixture {
    int alive, closes, cancels, invalid, unknown, floating;
};

struct renderer {
    struct fixture *fixture;
    int64_t frame;
};

static int64_t render(void *cookie, void *buffer, int64_t frames)
{
    struct renderer *r = cookie;
    int64_t count = 97 - r->frame;
    if (count > frames) count = frames;
    if (count > 3) count = 3; // Deliberately short reads.
    unsigned char *out = buffer;
    for (int64_t n = 0; n < count; n++) {
        if (r->fixture->floating) {
            float value = (float)(r->frame + n) / 128;
            uint32_t bits;
            memcpy(&bits, &value, sizeof(bits));
            put32(out + n * 8, bits);
            value = -value;
            memcpy(&bits, &value, sizeof(bits));
            put32(out + n * 8 + 4, bits);
            continue;
        }
        uint16_t value = (uint16_t)(r->frame + n);
        put16(out + n * 4, value);
        put16(out + n * 4 + 2, value + 100);
    }
    r->frame += count;
    return count;
}

static int64_t seek_renderer(void *cookie, int64_t frame)
{
    struct renderer *r = cookie;
    if (frame < 0 || frame > 97) return -1;
    r->frame = frame;
    return frame;
}

static void close_renderer(void *cookie)
{
    struct renderer *r = cookie;
    r->fixture->alive--;
    r->fixture->closes++;
    free(r);
}

static void cancel_renderer(void *cookie)
{
    struct renderer *r = cookie;
    r->fixture->cancels++;
}

static int open_renderer(void *user_data, const char *uri, mpv_pcm_cb_info *info)
{
    (void)uri;
    struct fixture *f = user_data;
    struct renderer *r = calloc(1, sizeof(*r));
    assert(r);
    r->fixture = f;
    f->alive++;
    info->cookie = r;
    info->sample_rate = 48000;
    info->channels = f->invalid == 1 ? 0 : 2;
    info->format = f->floating ? MPV_PCM_FORMAT_FLOAT32LE : MPV_PCM_FORMAT_S16LE;
    info->num_frames = f->unknown ? -1 : 97;
    info->read_fn = render;
    info->seek_fn = seek_renderer;
    info->close_fn = close_renderer;
    info->cancel_fn = cancel_renderer;
    if (f->invalid == 2) info->format = (mpv_pcm_format)999;
    if (f->invalid == 3) info->num_frames = INT64_MAX;
    if (f->invalid == 4) { info->sample_rate = INT_MAX; info->channels = 64; }
    if (f->invalid == 5) info->reserved[0] = 1;
    if (f->invalid == 6) info->struct_size = 0;
    return 0;
}

static void check_reads_and_seeks(void)
{
    struct fixture f = {0};
    struct mp_pcm_protocol protocol = {&f, open_renderer};
    mpv_stream_cb_info stream = {0};
    assert(mp_pcm_open(&protocol, "pcm-test://fixture", &stream) == 0);
    assert(f.alive == 1);
    assert(stream.size_fn(stream.cookie) == 80 + 97 * 4);
    unsigned char output[80 + 97 * 4];
    for (size_t n = 0; n < sizeof(output); n++)
        assert(stream.read_fn(stream.cookie, (char *)output + n, 1) == 1);
    assert(stream.read_fn(stream.cookie, (char *)output, 1) == 0);
    assert(memcmp(output, "RF64", 4) == 0);
    assert(memcmp(output + 72, "data", 4) == 0);
    for (int n = 0; n < 97; n++) {
        assert(output[80 + n * 4] == n);
        assert(output[80 + n * 4 + 2] == n + 100);
    }
    assert(stream.seek_fn(stream.cookie, 81) == 81);
    unsigned char part[7];
    assert(stream.read_fn(stream.cookie, (char *)part, sizeof(part)) == sizeof(part));
    assert(memcmp(part, output + 81, sizeof(part)) == 0);
    assert(stream.seek_fn(stream.cookie, -1) < 0);
    assert(stream.seek_fn(stream.cookie, sizeof(output) + 1) < 0);
    assert(stream.seek_fn(stream.cookie, 0) == 0);
    assert(stream.read_fn(stream.cookie, (char *)part, sizeof(part)) == sizeof(part));
    assert(memcmp(part, output, sizeof(part)) == 0);
    stream.cancel_fn(stream.cookie);
    assert(f.alive == 1 && f.cancels == 1);
    stream.close_fn(stream.cookie);
    assert(f.alive == 0 && f.closes == 1);
}

static void check_unknown_length_and_independent_opens(void)
{
    struct fixture f = {.unknown = 1};
    struct mp_pcm_protocol protocol = {&f, open_renderer};
    mpv_stream_cb_info first = {0}, second = {0};
    assert(mp_pcm_open(&protocol, "pcm-test://first", &first) == 0);
    assert(mp_pcm_open(&protocol, "pcm-test://second", &second) == 0);
    assert(!first.size_fn && !second.size_fn);
    assert(f.alive == 2);
    char output[1024];
    assert(first.read_fn(first.cookie, output, sizeof(output)) == 44 + 97 * 4);
    assert(first.read_fn(first.cookie, output, sizeof(output)) == 0);
    assert(second.read_fn(second.cookie, output, 4) == 4);
    assert(memcmp(output, "RIFF", 4) == 0);
    first.close_fn(first.cookie);
    second.close_fn(second.cookie);
    assert(f.alive == 0 && f.closes == 2);
}

static void check_invalid_open_cleanup(void)
{
    for (int invalid = 1; invalid <= 6; invalid++) {
        struct fixture f = {.invalid = invalid};
        struct mp_pcm_protocol protocol = {&f, open_renderer};
        mpv_stream_cb_info stream = {0};
        assert(mp_pcm_open(&protocol, "pcm-test://invalid", &stream) < 0);
        assert(f.alive == 0 && f.closes == 1);
    }
}

static void check_float_frames(void)
{
    struct fixture f = {.floating = 1};
    struct mp_pcm_protocol protocol = {&f, open_renderer};
    mpv_stream_cb_info stream = {0};
    assert(mp_pcm_open(&protocol, "pcm-test://float", &stream) == 0);
    unsigned char output[80 + 97 * 8];
    assert(stream.read_fn(stream.cookie, (char *)output, sizeof(output)) == sizeof(output));
    assert(output[56] == 3 && output[70] == 32);
    for (int n = 0; n < 97; n++) {
        float left, right;
        memcpy(&left, output + 80 + n * 8, 4);
        memcpy(&right, output + 80 + n * 8 + 4, 4);
        assert(left == (float)n / 128 && right == -left);
    }
    stream.close_fn(stream.cookie);
}

int main(void)
{
    check_reads_and_seeks();
    check_unknown_length_and_independent_opens();
    check_invalid_open_cleanup();
    check_float_frames();
    assert(mpv_pcm_cb_api_version() == 1);
    puts("PCM adapter tests passed");
    return 0;
}
