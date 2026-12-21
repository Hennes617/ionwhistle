# Reading a detection

A meteor can leave a brief trail of ionized air. Radio waves scattered by the trail can reach a receiver far from the transmitter. A mark on the waterfall is evidence of radio energy. Aircraft, electronic interference and transmitter behavior can produce similar marks. Treat both meteor labels as **candidates** and keep the original classification when reviewing a record.

## Signal path

```text
RTL-TCP · USB · demo · file
           │  CU8, 100 ms blocks
           ▼
   complex frequency shift → three stateful FIR filters → 12 kS/s
                                                            │
                 live spectrum ← windowed FFT ←─────────────┤
                                      │                     │
                             per-bin background         IQ ring
                                      │                     │
                             threshold and track ──────── event
                                                            │
                                                PNG · WAV · CF32
```

1. The input interleaves unsigned 8-bit I and Q samples. The hardware center is the target frequency minus one quarter of the sample rate minus `shift_hz`. This places the tuner DC artifact outside the detection band. A sample is centered at 127.5, divided by 128 and mixed by the repeating sequence 1, −j, −1, j with an optional continuous phase rotation for the extra shift.
2. The hardware rate stays at 1.2, 1.8 or 2.4 MS/s. Decimation by 10, 5 and then 2, 3 or 4 yields exactly 12 kS/s. Each stage uses a 32D+1 tap Kaiser FIR (β = 8, D = stage factor), retains 32D inputs and decimates with a polyphase filter. The default cutoff is 0.82/D of the stage's input Nyquist frequency. Output rate and factors are coupled to avoid aliasing and timestamp inconsistencies.
3. At 1024 samples a Hann window spans 85.33 ms. The default 20 ms step overlaps 784 samples. FFT bins are 11.71875 Hz apart. Actual resolution depends on window choice. The display shows ±4500 Hz. Bin amplitude equals 20 log₁₀ of FFT magnitude divided by window sum, with a small numerical floor. This is relative to complex full scale. Absolute received power in dBm needs external calibration.
4. The first two seconds estimate the temporal median in each bin. For each new frame, add the background residual clipped to ±5 dB times the hop duration divided by `noise_seconds` (8 s). Reported SNR is the difference from the previous local estimate in dB. It depends on FFT parameters. Changing gain, antenna, site or bin width can change the distribution.
5. The search defaults to ±1800 Hz. A mask removes an inclusive interval in Hz relative to the target. An exponential occupancy estimate integrates hits above threshold minus 3 dB over a 4 s time constant. Bins at 86% occupancy are excluded. A broadband flag applies when more than 28% of displayed bins exceed their baselines by 9 dB.
6. The strongest eligible bin above 13 dB starts a track. A gap shorter than 240 ms bridges detections. During continuous activity the track closes after 15 s, then needs a second of quiet to rearm. Tracks of at least five points can lose isolated jumps larger than 180 Hz or four bins, whichever is larger, if at least 75% of points remain. Duration includes merged gaps. Hit time only counts retained steps.
7. The trace contains elapsed seconds from the first retained step, frequency relative to target in Hz, and the local SNR in dB. The fitted slope in Hz/s uses least squares. Oscillator offsets and drift enter these measurements. Broadband interference has no meaningful single Doppler. A single receiver cannot infer an orbit from these values.

## Decision order at default settings

| First matching condition | Label |
| --- | --- |
| Narrowband and less than 80 ms of hits | Short Signal |
| Broadband, or longer than 6 s with a span under two bins | Interference |
| Longer than 4 s and fitted residual standard deviation below 80 Hz | Aircraft-like Reflection |
| Residual standard deviation over 180 Hz, or longer than 4 s | Unknown |
| Peak ≥ 19 dB and duration ≥ 120 ms | Probable Meteor |
| Other accepted track | Possible Meteor |

These are transparent operating heuristics. Confidence is null because the detector has no calibrated probability model. The detector follows **one dominant ridge**. Simultaneous events may merge or hide weaker echoes. A new stationary carrier can temporarily dominate before the occupancy filter engages. Flight reflections can be short. Do not equate manual review with independent physical confirmation.

## Calibration and timing

The receiver measures the fraction of input components at either 8-bit rail over up to ten seconds. Above 0.1% it reports possible clipping. Inspect the gain and reduce it in small steps before checking again. The gain field reports the request, since RTL-TCP gives no reliable acknowledgement. The carrier count groups adjacent bins with background 15 dB above the median or persistent occupancy. This count can include legitimate wide signals. After warm-up and ten block observations, the suggested threshold is the ceiling of the median of recent block peaks plus 3 dB, bounded to 13–30 dB. This heuristic avoids overreacting to isolated bright tracks. Inspect a longer quiet recording before changing sensitivity. The software never infers PPM from an unverified line.

The first buffered block's arrival time minus 100 ms anchors UTC. Later offsets follow sample count. Network buffering, clock drift, FIR delay and FFT windows limit absolute accuracy. The network latency field measures connection setup through the RTL0 header and command writes. There are no hardware timestamps or packet-loss counters. Reconnect starts a new session and resets detector state.

## Files and experiments

The event spectrogram shows −4 to +30 dB relative to local background with the latest frame on top. Up to 400 ms of history including the first hit, plus the closing gap, extend beyond the reported hit duration. Short events keep an indexed PNG with one pixel per measured cell and no IQ. Optional audio shifts the baseband by 2200 Hz, takes the real component and normalizes to 16-bit mono at 12 kHz. Optional IQ clips use little-endian pairs of float32 at 12 kS/s after filtering.

Replay accepts a headerless **CU8** file named `replay.cu8` in the working directory. Select the matching hardware sample rate and center convention above. At defaults this means 2.4 MS/s and 142450000 Hz hardware center. Short final blocks are discarded. The replay archive uses playback time. At end of file the receiver waits for a new configuration. A saved filtered CF32 clip has a different format. For command-line analysis without an archive use `python simulator.py --replay recording.cu8` at defaults.

Run from the project directory with Python dependencies installed.

```sh
python benchmark.py
python validation.py
python simulator.py --benchmark
python -m pytest -q tests/test_inputs.py tests/test_station.py
```

The [timed benchmark](docs/benchmark.json) runs a paced 21 s demo cycle with a fixed seed, raw generation, conversion, detection, PNG encoding and calibration. RSS is sampled every 20 ms. CPU percent is relative to one core. The web server, storage and browser are excluded. This one run on ARM64 macOS used 4.141 CPU seconds in 21.005 s and reached 152.58 MiB sampled RSS. Recheck on the intended host.

The [sensitivity experiment](docs/sensitivity.txt) uses independent seeds 101–103 per amplitude scale. Fixtures include complex white noise (σ=0.04 per component), an 840 Hz carrier, decaying chirps lasting 0.23, 0.65 and 1.8 s, a 6.5 s aircraft-like chirp and a 30 ms noise impulse. Each line gives amplitude multiplier, seed, counts of candidate starts in the three meteor windows and outside, then all labels. Matching starts from 200 ms before each injection to its end. At 0.25× amplitude the weakest chirp was a candidate in two of three runs. At 0.08× it was missed in all three. Both brighter chirps remained candidates in all six runs. The controls without chirps had no meteor candidates, but one short signal. The extra 12 ms burst belongs only to the interactive demo. These fixtures provide regression checks. Field accuracy needs blind, independently annotated recordings, including missed events and long quiet intervals.

## References and device limits

- [BRAMS, Radio meteor theory](https://brams.aeronomie.be/more/radio-meteor) explains scattering geometry, ionization and trail evolution.
- [Reconstructing Meteoroid Trajectories Using Forward Scatter Radio Observations From the BRAMS Network, Radio Science (2023)](https://doi.org/10.1029/2023RS007697) treats timing uncertainties and multi-station geometry.
- [BRAMS, Automatic detection](https://brams.aeronomie.be/data/data-analysis/automatic-detection) describes a separate labeled-spectrogram approach. Its results cannot be transferred to this detector.
- [RTL-SDR Blog V4 user guide](https://www.rtl-sdr.com/v4/) covers the updated driver requirement. Check driver support on the actual host or in the container. A successful discovery alone does not establish reliable reception.

USB discovery opens each accessible tuner briefly to read gain steps. Listed rates are the application's supported set. Use unique serial numbers, check the device mapping and permissions, close other clients and resolve any DVB kernel-driver conflict. Only one active RTL-TCP client is normally possible. V3, V4, NESDR and R820T/T2/R828D variants remain physically unverified. A source backend must supply continuous 100 ms CU8 blocks with the documented offset. Adding Airspy, SDRplay or receive-only HackRF through SoapySDR would require format conversion, capability negotiation and tests of clipping and backpressure. SDR++ server requires a separate protocol adapter. None of these additional backends is enabled.

## Transmitter profile provenance

The [Dourbes beacon operator](https://brams.aeronomie.be/brams-network/dourbes-beacon) specifies 49.970 MHz, right-hand circular polarization and 50.0972° N, 4.5847° E. [Dolinský, Dorotovič and Vidovenec, IMC 2014](https://www.imo.net/imcs/imc2014/imc2014_dolinsky.pdf) report 143.050 MHz and 47.3480° N, 5.5151° E for GRAVES. These are historical or published reference data. Neither operational status nor coverage is inferred. The wizard computes spherical great-circle distance and initial azimuth to the transmitter. A scatter point may lie well away from this bearing.

## Whole-station benchmark

On a disposable ARM64 Linux VM with two virtual CPUs and 3 GiB RAM, the 0.1.0-alpha.1 process used 41.78% of one core over 42.07 seconds. Sampled peak RSS was 173.75 MiB. A single client received 406 spectra without a receiver disconnect. This includes synthetic IQ generation, API, SQLite and WebSocket serialization. Browser rendering and the client process are excluded. This short run does not predict Raspberry Pi performance or establish minimum memory requirements.

To reproduce, start a separate Docker Compose demo without a password, leave the 2.4 MS/s defaults unchanged and wait until the station is receiving. From the project directory run

```sh
docker compose exec -T station python - < scripts/measure_station.py
```

The client samples server RSS on every message, requests the status and six recent events every 20 spectra and measures user plus system CPU time. [Recorded result](docs/station-benchmark.json).
