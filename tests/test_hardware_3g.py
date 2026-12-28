"""Unit tests for Section 3g MLFB classification and Hardware & TOs table rendering."""

from open_zap.extractor import extract_hardware_mlfbs
from open_zap.html_dossier import classify_mlfb, render_html_dossier


def test_classify_mlfb() -> None:
    assert classify_mlfb("6ES7 515-2AM02-0AB0") == "CPU"
    assert classify_mlfb("6ES7 521-1BH00-0AB0") == "I/O"
    assert classify_mlfb("6SL3 210-1KE11-8UB2") == "DRIVE"
    assert classify_mlfb("1FK2 104-5AK00-0MA0") == "MOTOR"
    assert classify_mlfb("6AV2 124-0GC01-0AX0") == "HMI"
    assert classify_mlfb("6GK7 542-5DX00-0XE0") == "CP"
    assert classify_mlfb("UNKNOWN-123") == "DEVICE"


def test_hardware_tab_section_3g_populated_and_empty() -> None:
    empty_html = render_html_dossier({"project_name": "Empty", "hardware_mlfbs": []})
    assert 'id="tab-hw"' in empty_html
    assert "hw_empty_note" in empty_html
    assert "DEVICES &amp; MODULES" in empty_html

    pop_html = render_html_dossier(
        {
            "project_name": "Station",
            "hardware_mlfbs": [
                "6ES7 515-2AM02-0AB0",
                "6SL3 210-1KE11-8UB2",
                "1FK2 104-5AK00-0MA0",
            ],
            "technology_objects": {"instances": ["Axis_Belt"], "types": ["TO_SpeedAxis"]},
            "hmi_inventory": {"screens": ["MainScreen"], "widgets": []},
        }
    )
    assert "hw-toolbar" in pop_html
    assert "Download hardware.csv" in pop_html
    assert "DEVICES &amp; MODULES" in pop_html
    assert "DRIVES, AXES &amp; TECHNOLOGY OBJECTS" in pop_html
    assert "HMI INVENTORY" in pop_html
    assert ">CPU<" in pop_html
    assert ">DRIVE<" in pop_html
    assert ">MOTOR<" in pop_html
    assert "Axis_Belt" in pop_html
    assert "MainScreen" in pop_html


def test_extract_hardware_mlfbs_filters_wildcards_and_deduplicates() -> None:
    blob = (
        b"6AV2 104-0xxxx-xxxx "
        b"1FK2103-4AG0x-xMxx "
        b"1FK2103-4AGxx-xxxx "
        b"6ES7 515-2AM02-0AB* "
        b"6ES7211-1AE40-0XB0 "
        b"6ES7 211-1AE40-0XB0 "
        b"6SL3210-1KE11-8UB2"
    )
    assert extract_hardware_mlfbs(blob) == [
        "6ES7 211-1AE40-0XB0",
        "6SL3 210-1KE11-8UB2",
    ]


def test_extract_cpu_devices_pairing_dedup_and_window() -> None:
    from open_zap.extractor import extract_cpu_devices

    single = b"\x00PLC_1\x00CPU\x006ES7214-1AG40-0XB0\x00"
    assert extract_cpu_devices(single) == [
        {"name": "PLC_1", "mlfb": "6ES7 214-1AG40-0XB0", "family": "S7-1200"}
    ]

    dual = (
        b"PLC_1 ... 6ES7 515-2AM02-0AB0 ... PLC_1 ... 6ES7515-2AM02-0AB0"
        + (b"." * 1200)
        + b"PLC_2 ... 6ES7 212-1AE40-0XB0"
        + (b"." * 1200)
        + b"PLC_9"
        + (b"." * 700)
        + b"6ES7 511-1AK02-0AB0"
    )
    assert extract_cpu_devices(dual) == [
        {"name": "PLC_1", "mlfb": "6ES7 515-2AM02-0AB0", "family": "S7-1500"},
        {"name": "PLC_2", "mlfb": "6ES7 212-1AE40-0XB0", "family": "S7-1200"},
    ]

    u16_blob = ("PLC_3  6ES7 516-3AN02-0AB0").encode("utf-16le")
    assert extract_cpu_devices(u16_blob) == [
        {"name": "PLC_3", "mlfb": "6ES7 516-3AN02-0AB0", "family": "S7-1500"}
    ]

    assert extract_cpu_devices(b"") == []


def test_hardware_tab_cpu_stations_table_present_and_omitted() -> None:
    empty_html = render_html_dossier({"project_name": "NoDevs", "devices": []})
    assert 'data-i18n="hw_sec_cpu_stations"' not in empty_html

    pop_html = render_html_dossier(
        {
            "project_name": "DualCPU",
            "devices": [
                {"name": "PLC_1", "mlfb": "6ES7 515-2AM02-0AB0", "family": "S7-1500"},
                {"name": "PLC_2", "mlfb": "6ES7 214-1AG40-0XB0", "family": "S7-1200"},
            ],
        }
    )
    assert 'data-i18n="hw_sec_cpu_stations"' in pop_html
    assert "DETECTED CPU STATIONS" in pop_html
    assert "ESTACIONES CPU DETECTADAS" in pop_html
    assert "PLC_1" in pop_html
    assert "PLC_2" in pop_html
    assert "6ES7 515-2AM02-0AB0" in pop_html
    assert "S7-1500" in pop_html
    assert "S7-1200" in pop_html
