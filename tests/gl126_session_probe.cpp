/* Offline probe for the SANE open/parameter path -- used only by
   tests/test_sane_open_params.py. NOT part of the SANE backend build.

   Unlike gl126_ops_probe.cpp (which compiles sane/gl126_ops.cpp standalone
   with no genesys headers), this probe links the BUILT libsane-genesys.so
   and calls the real CommandSetGl126::calculate_scan_session() on a real
   gl126 Genesys_Device + sensor. It reproduces the option/parameter flow
   that runs inside sane_open (genesys init_options -> calc_parameters ->
   calculate_scan_session), which is where the 2026-09-11 regression lived:
   genesys sets its default mode GRAY (colour filter GREEN) and computes
   parameters once before the frontend applies --mode Color, and the colour-
   shift invariant threw on that default, so sane_open failed before any
   scan. The standalone op-probe can never catch that -- the throw needs
   compute_session(), the sensor tables and the model, i.e. the whole
   backend.

   Usage:
     session <dpi> <color|gray> <none|red|green|blue> <visible|ir> [frame] [pull] [slide]

   With the trailing word `slide`: settings.slide_holder is set (the
   "holder" option = slide), so a dual profile's session is sized from
   its slides[] ledger (opening `frame`, 1-4) instead of frames[]; on
   plain 3600 dpi, which has no slide ledger, the parameter path falls
   back to the strip ledger (tolerant, the preflight refuses the scan
   itself later), so the probe must print OK there, not THROW.

   With the trailing word `pull` (Test 68's gap): the probe gives the device
   a counting mock interface, builds the REAL image pipeline and pulls every
   delivered row through it, exactly as genesys_read_ordered_data does on
   hardware, and appends
     pulls=<chunk reads> pulled=<raw bytes> expected=<raw total> tail=<bytes>
   where tail is what the backend arms the pass with (unconsumed_tail_bytes).
   The core stops pulling once the last delivered line is produced, so for
   ir3600 pulled < expected (the far-end crop): pulled + tail == expected is
   the invariant the drain in end_scan relies on.

   Prints one line:
     OK channels=<n> lines=<n> pixels=<n> max_shift=<n> output_lines=<n>
   or, when calculate_scan_session throws (as the buggy build did on the
   GRAY default):
     THROW <message>
   Exit code is 0 on either (a throw is a valid outcome to assert on); 2 on
   a usage/setup error. */

#include "low.h"
#include "gl126.h"
#include "error.h"
#include "test_scanner_interface.h"
#include "gl126_ops.h"

#include <memory>
#include <vector>

#include <cstdio>
#include <cstring>
#include <string>

using namespace genesys;

namespace {
/* The mock interface with a counted bulk_read_data: what build_image_pipeline's
   USB source calls per chunk. Data content is irrelevant to the pull count. */
class CountingInterface : public TestScannerInterface {
public:
    using TestScannerInterface::TestScannerInterface;
    std::size_t pulls = 0;
    std::size_t bytes = 0;
    /* Every raw byte gets a value that is a function of its absolute
       position in the pass and is never 0, so a node that drops, truncates
       or zero-pads part of a row is visible in the delivered content
       (the IR run of 2026-09-12 delivered one third of each row). */
    static std::uint8_t pattern(std::size_t abs)
    {
        return static_cast<std::uint8_t>(((abs * 7 + 13) & 0xff) | 0x01);
    }
    void bulk_read_data(std::uint8_t addr, std::uint8_t* data, std::size_t size) override
    {
        (void) addr;
        for (std::size_t i = 0; i < size; ++i) {
            data[i] = pattern(bytes + i);
        }
        ++pulls;
        bytes += size;
    }
};
} // namespace

int main(int argc, char** argv)
{
    if (argc < 5) {
        std::fprintf(stderr,
            "usage: %s <dpi> <color|gray> <none|red|green|blue> <visible|ir> [frame]\n",
            argv[0]);
        return 2;
    }
    unsigned dpi = static_cast<unsigned>(std::stoul(argv[1]));
    std::string mode = argv[2], filter = argv[3], method = argv[4];
    unsigned frame = (argc > 5 && std::string(argv[5]) != "pull" && std::string(argv[5]) != "slide")
        ? static_cast<unsigned>(std::stoul(argv[5])) : 1;
    bool pull = false;
    bool slide = false;
    // Trailing words, in any order after [frame]: `pull` (see above) and
    // `slide` (the "holder" option set to the slide holder:
    // settings.slide_holder, so the session is sized from slides[]).
    for (int i = 5; i < argc; i++) {
        if (std::string(argv[i]) == "pull") pull = true;
        if (std::string(argv[i]) == "slide") slide = true;
    }

    // The tables sane_init() builds (genesys.cpp), so find_sensor and the
    // model list are populated.
    genesys_init_sensor_tables();
    genesys_init_frontend_tables();
    genesys_init_gpo_tables();
    genesys_init_memory_layout_tables();
    genesys_init_motor_tables();
    genesys_init_usb_device_tables();

    const Genesys_Model* model = nullptr;
    for (const auto& entry : *s_usb_devices) {
        if (entry.model().model_id == ModelId::PLUSTEK_OPTICFILM_135I) {
            model = &entry.model();
            break;
        }
    }
    if (model == nullptr) {
        std::fprintf(stderr, "gl126 model not found in s_usb_devices\n");
        return 2;
    }

    Genesys_Device dev;
    dev.model = model;
    sanei_genesys_init_structs(&dev);
    CountingInterface* counting = nullptr;
    if (pull) {
        auto iface = std::unique_ptr<CountingInterface>(
            new CountingInterface(&dev, 0x07b3, 0x1436, 0x0100));
        counting = iface.get();
        dev.interface = std::move(iface);
    }

    Genesys_Settings s;
    s.scan_method = (method == "ir") ? ScanMethod::TRANSPARENCY_INFRARED
                                     : ScanMethod::TRANSPARENCY;
    s.scan_mode = (mode == "color") ? ScanColorMode::COLOR_SINGLE_PASS
                                    : ScanColorMode::GRAY;
    if (filter == "red")        s.color_filter = ColorFilter::RED;
    else if (filter == "green") s.color_filter = ColorFilter::GREEN;
    else if (filter == "blue")  s.color_filter = ColorFilter::BLUE;
    else                        s.color_filter = ColorFilter::NONE;
    s.xres = dpi;
    s.yres = dpi;
    s.depth = 16;
    s.frame = frame;
    s.slide_holder = slide;
    // A plausible raw window, as genesys' own calc_parameters passes before
    // the profile is pinned (the real values are overwritten for a capture,
    // and left as-is for the tolerant preliminary path).
    s.pixels = 876;
    s.requested_pixels = 876;
    s.lines = 927;
    s.tl_x = 0.0;
    s.tl_y = 0.0;

    unsigned channels = (s.scan_mode == ScanColorMode::COLOR_SINGLE_PASS) ? 3 : 1;

    try {
        const Genesys_Sensor& sensor =
            sanei_genesys_find_sensor(&dev, dpi, channels, s.scan_method);
        gl126::CommandSetGl126 cmd;
        ScanSession sess = cmd.calculate_scan_session(&dev, sensor, s);
        /* The delivered width the frontend sees is the pipeline's output
           width -- what calculate_scan_parameters() reports as
           pixels_per_line. build_image_pipeline only constructs nodes here
           (no device I/O until a row is pulled), so it is safe offline and
           is the authoritative check that the host ScaleRows resamples the
           anisotropic dpi2400 raw width (pixels) to the delivered width
           (requested_pixels). */
        auto pipeline = build_image_pipeline(dev, sess, 0, false);
        unsigned delivered = static_cast<unsigned>(pipeline.get_output_width());
        std::printf("OK channels=%u lines=%u pixels=%u max_shift=%u output_lines=%u "
                    "requested=%u delivered=%u raw_line_bytes=%u",
                    sess.params.channels, sess.params.lines, sess.params.pixels,
                    sess.max_color_shift_lines, sess.output_line_count,
                    sess.params.get_requested_pixels(), delivered,
                    static_cast<unsigned>(sess.output_line_bytes_raw));
        if (pull && counting != nullptr) {
            /* genesys_read_ordered_data pulls params.lines rows of the
               pipeline's output; the source node reads a chunk whenever its
               buffer runs dry. Count what reaches the (mock) wire. */
            std::vector<std::uint8_t> row(pipeline.get_output_row_bytes());
            std::size_t rows = pipeline.get_output_height();
            std::size_t raw_row_bytes = sess.output_line_bytes_raw;
            std::size_t zero_bytes = 0;      // pattern bytes are never 0
            /* Content, per channel: delivered row k, channel c must be the
               raw line the colour shift and the parity select --
                 plain: raw row k + shift_c
                 dual:  raw row 2*(k + shift_c) + parity
               and at 7200 dpi an odd pixel comes 4 lines later still
               (k + 4): the sensor's second pixel row.
               (shift_c = the session's colour_shift_lines for that channel;
               RGB161616: channel c of pixel p is bytes p*6 + c*2 .. +2).
               Only when the delivered width is the raw width (dpi2400's
               ScaleRows resamples the row; only the zero check applies). */
            bool exact = (pipeline.get_output_row_bytes() == raw_row_bytes);
            std::size_t row_mismatch = 0;
            unsigned shifts[3] = {sess.color_shift_lines_r, sess.color_shift_lines_g,
                                  sess.color_shift_lines_b};
            unsigned parity = sess.gl126_keep_parity;
            for (std::size_t i = 0; i < rows; ++i) {
                if (!pipeline.get_next_row_data(row.data())) {
                    break;
                }
                for (std::uint8_t b : row) {
                    if (b == 0) ++zero_bytes;
                }
                if (exact) {
                    bool bad = false;
                    for (unsigned c = 0; c < 3 && !bad; ++c) {
                        for (std::size_t p = 0; p < raw_row_bytes / 6 && !bad; ++p) {
                            std::size_t line = i + shifts[c] + ((dpi == 7200 && p % 2) ? 4 : 0);
                            std::size_t raw_row = (parity > 1) ? line : 2 * line + parity;
                            std::size_t base = raw_row * raw_row_bytes;
                            for (std::size_t b = 0; b < 2; ++b) {
                                std::size_t j = p * 6 + c * 2 + b;
                                if (row[j] != CountingInterface::pattern(base + j)) {
                                    bad = true;
                                    break;
                                }
                            }
                        }
                    }
                    if (bad) ++row_mismatch;
                }
            }
            std::size_t tail = gl126::unconsumed_tail_bytes(
                sess.optical_line_count, 0u, sess.output_line_bytes_raw,
                sess.buffer_size_read);
            std::printf(" pulls=%zu pulled=%zu expected=%zu tail=%zu zero_bytes=%zu "
                        "exact=%d row_mismatch=%zu",
                        counting->pulls, counting->bytes,
                        static_cast<std::size_t>(sess.output_total_bytes_raw), tail,
                        zero_bytes, exact ? 1 : 0, row_mismatch);
        }
        std::printf("\n");
    } catch (const SaneException& e) {
        std::printf("THROW %s\n", e.what());
    }
    return 0;
}
