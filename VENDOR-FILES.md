# Vendor files (not included)

The stock firmware image is not redistributed here. Take it from a Thor (`/vendor/firmware/mcuapp_firmware.bin` on the stock Android install) or from the LineageOS vendor files, and check the SHA-256 so you know it is the one decompiled.

```
curl -fL -o mcuapp_firmware.bin https://raw.githubusercontent.com/TheMuppets/proprietary_vendor_ayn_odin2thor/lineage-24.0/proprietary/vendor/firmware/mcuapp_firmware.bin
```

```
af2b2d2938cd79f2c14fc574790bb6798fcde9d18e2822e4bf0b8f4f964b9766  mcuapp_firmware.bin (19376 bytes, 09.001.01)
```

The build compares against it at `/opt/thor-mcu-answer-key/mcuapp_firmware.bin`, root-owned and read-only, so the sources cannot be fitted to a writable copy.
