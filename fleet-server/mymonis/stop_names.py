"""Explicit passenger/controller aliases; never merge opposite platforms by name."""
import re,unicodedata
def plain(text):
 text=unicodedata.normalize('NFD',str(text).casefold().replace('ł','l'))
 return re.sub(r'[^a-z0-9]+',' ',''.join(c for c in text if not unicodedata.combining(c))).strip()
RAJ={'rzeszowska raj','debica rzeszowska raj','debica cpn','debica rzeszowska cpn'}
def key(text):
 value=plain(text)
 return 'debica rzeszowska raj' if value in RAJ else value
