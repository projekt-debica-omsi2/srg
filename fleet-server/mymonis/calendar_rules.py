"""Clearly labelled schedule estimates; never invent a GPS observation."""

from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
WARSAW=ZoneInfo('Europe/Warsaw')

def easter(year):
 a=year%19;b=year//100;c=year%100;d=b//4;e=b%4;f=(b+8)//25;g=(b-f+1)//3;h=(19*a+b-d-g+15)%30;i=c//4;k=c%4;l=(32+2*e+2*i-h-k)%7;m=(a+11*h+22*l)//451;n=h+l-7*m+114
 return date(year,n//31,n%31+1)

def runs_on(trip,day):
 if "serviceDates" in trip:return day.isoformat() in trip["serviceDates"]
 # Existing duties are weekday-only unless explicit serviceDays are supplied (Mon=0).
 if day.weekday() not in trip.get('serviceDays',[0,1,2,3,4]):return False
 code=trip.get('serviceCode','');upper=code.upper();e=easter(day.year)
 holidays={(1,1),(1,6),(5,1),(5,3),(8,15),(11,1),(11,11),(12,25),(12,26)}
 if day.year>=2025:holidays.add((12,24))
 work=day.weekday()<5 and (day.month,day.day) not in holidays and day not in {e,e+timedelta(days=1),e+timedelta(days=49),e+timedelta(days=60)}
 if ((not code and 'serviceDays' not in trip) or upper.startswith(('D','S'))) and not work:return False
 if 'n' in code and ((day.month,day.day) in {(12,24),(12,31)} or day==e-timedelta(days=1)):return False
 if 'x' in code and ((day.month,day.day) in {(5,2),(10,14)} or day==e+timedelta(days=61)):return False
 if upper.startswith('S'):
  if not date(2026,9,1)<=day<=date(2027,6,25):return False
  if any(a<=day<=b for a,b in [(date(2026,12,23),date(2027,1,1)),(date(2027,1,18),date(2027,1,31)),(date(2027,3,25),date(2027,3,30))]):return False
 return True
