import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'venv'))

import pandas as pd
from backend.venv.unit18_engine import process_dataframe

test_paths = [
    r"D:\Onedrive_MN\Brakes India Private Limited\LVBU Documents - Unit 18\MAINTENANCE\U18_MAINT_CALIBRATION_RECORD2_2018-2019.pdf",
    r"D:\Onedrive_MN\Brakes India Private Limited\LVBU Documents - Unit 18\MANUFACTURING\BRACKETASSYOUTPUT\2023\1-1-2023_20-1-2023.pdf",
    r"D:\Onedrive_MN\Brakes India Private Limited\LVBU Documents - Unit 18\SUPPLY\IMPORTMATERIAL\2024\15-April2024.pdf"
]

df = pd.DataFrame({"File Name": test_paths})
df_out = process_dataframe(df)

print(df_out[["Module", "Assembly_Line", "Product", "Customer", "Document_Type"]].to_string())
