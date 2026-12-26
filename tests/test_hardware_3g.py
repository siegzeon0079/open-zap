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
