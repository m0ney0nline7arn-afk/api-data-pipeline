import pandas as pd

from src.exporter import export_data


def test_export_data(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.exporter.OUTPUT_DIR",
        tmp_path
    )

    df = pd.DataFrame([
        {
            "id": 1,
            "userId": 1,
            "title": "Test",
            "body": "Test body"
        }
    ])

    csv_path, excel_path = export_data(df)

    assert csv_path.exists()
    assert excel_path.exists()

    csv_df = pd.read_csv(csv_path)
    excel_df = pd.read_excel(excel_path)

    assert len(csv_df) == 1
    assert len(excel_df) == 1

    assert list(csv_df.columns) == list(df.columns)
    assert list(excel_df.columns) == list(df.columns)