# KNXnet/IP gateway

The Python gateway connects a KNX IP interface or router to a DALI line through [SerialBridge](serial.md). It uses [XKNX](https://xknx.io/) for KNXnet/IP and cEMI, with one ordered worker for DALI operations. Use an existing KNX installation with appropriate group objects and a free tunnel or routing address. The project does not include a native twisted-pair interface or an ETS product database.

## Start

1. Verify the DALI line with [the hardware guide](hardware.md). Close any serial monitor or other client.
2. In a Python 3.11+ virtual environment, run `python -m pip install ".[knx]"`.
3. Copy [examples/knx.json](../examples/knx.json) to a local configuration file. Match each group address, DPT and DALI target to the installation. Use canonical three-level group addresses. The loader rejects duplicate keys, unsupported DPTs, bad target ranges, and the reserved all-zero address.
4. Start one mode on a trusted, isolated automation network. The addresses below are examples. Replace the IP, serial device and configuration path.

```sh
opendali-knx my-lights.json --port /dev/ttyACM0 --gateway 192.0.2.20
```

For multicast routing, allocate an unused individual address on the correct KNX line and select the local interface.

```sh
opendali-knx my-lights.json --port /dev/ttyACM0 --routing 1.1.230 --local-ip 192.0.2.10
```

The CLI uses ordinary UDP tunneling or routing. It does not configure KNX IP Secure or Data Secure. Avoid exposing it to untrusted networks. Restart the gateway after a USB disconnect, malformed serial stream or mapping change.

## Mapping behavior

| Example group | DPT | DALI effect | Reads |
| --- | --- | --- | --- |
| `1/1/1` | 1.001 switch | False sends OFF. True recalls the configured maximum. | Actual level above zero is on |
| `1/1/2` | 5.001 scaling | Map raw 0…255 to direct arc 0…254 with rounding. | Actual arc, scaled back to 0…255 |
| `1/1/3` | 3.007 relative dimming | Query actual level, add or subtract the specified fraction of the arc range, clamp and send. Step code zero stops a fade. | None |
| `1/1/4` | 7.600 colour temperature | Two bytes in kelvin, big-endian. Set and activate DT8 Tc on short address 1. | None |
| `1/1/5` | 232.600 RGB | Map each of three RGB bytes to 0…254 and activate DT8 RGB on short address 2. | None |
| `1/2/1` | 1.001 switch | Operate every lamp in DALI group 3. | None |
| `1/2/2` | 17.001 scene number | Recall raw scenes 0…15 in group 3. These are generally displayed as 1…16 in KNX tools. Ignore higher numbers. | None |

DPT 3.007 requires a short address. Step codes 1…7 request 100%, 50%, 25%, 12.5%, 6.25%, 3.125% and 1.5625% respectively, with bit 3 indicating increase. Each telegram selects one target level. Set a suitable hardware fade time if a button should ramp until release. The percentages refer to the DALI code range. A fixture's dimming curve determines actual light output. See the [ABB relative dimming description](https://library.e.abb.com/public/edce49f585e54c8e811fc08989dd4cb9/ho_Universal-Dimmaktoren_120511_en_ABB_Rev02.pdf) and [MDT datapoint examples](https://www.mdt.uk/fileadmin/user_upload/SCN-LOG1-02_MDT_TM_V10_EN.pdf).

Map colour objects only to compatible DT8 fixtures. Match the fixture's temperature limits and configure its RGB control mode first. Colour changes leave arc power and non-RGB channels alone. See [Schneider Electric's temperature control guide](https://productinfo.se.com/systemd_knx_secure_pb_dynamic_labeling_guides/mtn619x-6010s-pb-dynamic-labeling-sw-user-guide/English/BM_MTN619x-6010S_SW_PB_dynamic_labeling_DD00870253.xml/%24/ColorTemperatureControl-21B38B23) and the [MDT RGB group object description](https://www.mdt.uk/fileadmin/user_upload/user_upload/download/MDT_TM_SCN_04_DALI_Control_PRO64_Gateway.pdf#page=136).

Only mapped incoming GroupValueWrite telegrams cause writes. Reads for short-address switches and brightness produce a GroupValueResponse on the same address after querying actual level. A silent or invalid response produces no status. Group and broadcast reads are ignored to avoid conflicting replies. Outgoing telegrams, responses, unrecognized addresses and malformed payloads are ignored. There is no automatic status broadcast or DALI event forwarding.

The queue holds 64 pending operations. Excess traffic is dropped with a warning. Test the intended rate, especially for sliders and relative dimmers. Commission and configure DALI gear separately while the gateway is stopped.

## Verification

`pytest -q tests/test_knx.py tests/test_tunnel.py tests/test_serial.py` checks datapoint conversions, a real UDP tunnel to a loopback test peer, and a simulated Arduino sketch over a pseudo-terminal. Routing and real KNX installations require hardware testing. In a group monitor, send a level write to a mapped short address, let the fade complete, then issue a read. Expect one response. Ensure no other device is configured to answer the same group read.
