# Live pulse over Bluetooth (Heart Rate service 0x180D)

The Bluetooth SIG Heart Rate Service (0x180D) with the Heart Rate Measurement characteristic (0x2A37) is the
standard way chest straps and some wearables broadcast pulse. A Mac can read it directly with CoreBluetooth: no
account, no internet, no vendor API.

## Which devices broadcast

| Device | Broadcast | Note |
| --- | --- | --- |
| Chest straps (Polar H9/H10, Garmin HRM, Wahoo TICKR and similar) | yes, it is what they are for | a strap may accept only one or two Bluetooth connections at a time |
| WHOOP | "Heart Rate Broadcast", turned on in the WHOOP app | worked in practice with this receiver |
| Garmin watches | some models have "Broadcast Heart Rate" | whether a given model broadcasts over Bluetooth (not only ANT+) is not verified here; try it |
| Oura Ring, Apple Watch | not stated by the vendors | assume no; their pulse comes through the API or Apple Health, not live |

## Install (only if the person wants live pulse)

```bash
scripts/pulse/install_pulse_receiver.sh ~/MEALTH "WHOOP"
```

The second argument is part of the sensor's Bluetooth name; leave it empty to take the first broadcast found. The
script:

1. compiles `heart_rate_receiver.swift` with `xcrun swiftc` (needs Xcode Command Line Tools) and runs its self-test
   (eight byte patterns for the 0x2A37 flags: 8/16-bit value, sensor contact, energy expended, RR intervals);
2. wraps it into `~/Library/Application Support/MEALTH/MEALTH Pulse.app`, ad-hoc signed, background only;
3. installs the launchd agent `local.mealth.pulse`; log in `data/logs/pulse.log`.

On the first start macOS asks whether "MEALTH Pulse" may use Bluetooth. **Only the person can allow it**; never
click it for them. Every rebuild changes the signature, so macOS asks again.

Remove: `scripts/pulse/install_pulse_receiver.sh --uninstall`.

## Data

The receiver writes `data/pulse.sqlite3`: one row per notification (`session` = the sensor's Bluetooth name, `stamp`
in milliseconds, local `day`, `bpm`). The page reads the latest row every two seconds: it is "live" when it is at most
60 seconds old, and the chip says which sensor sent it and "Bluetooth Heart Rate (0x180D) on this Mac". Nothing
leaves the Mac. The live pulse is not copied into the daily store; daily heart numbers come from the device's API or
Apple Health.
