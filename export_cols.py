import pandas as pd

archivo = "./Recursos Hackthon 2026.xlsx"

sheet_name="Consultorios x Clinica"

hojas = pd.read_excel(archivo, sheet_name=sheet_name, nrows=3)

print(sheet_name)
for nombre, df in hojas.items():
    print(f"\n=== {nombre} ===")
    print(df.dtypes)
