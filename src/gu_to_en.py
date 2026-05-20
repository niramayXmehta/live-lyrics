from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

with open("b1_gu.txt", encoding="utf-8") as f:
    lines = f.readlines()

romanised = [
    transliterate(line, sanscript.GUJARATI, sanscript.ITRANS)
    for line in lines
]

with open("b1_english.txt", "w", encoding="utf-8") as f:
    f.writelines(romanised)

print("Done → b1_english.txt")