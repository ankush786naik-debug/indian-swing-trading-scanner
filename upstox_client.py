"""Read-only Upstox Analytics API client."""
import gzip,json,os,time
from collections import deque
from urllib.parse import quote
import requests
BASE="https://api.upstox.com"
MASTER="https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
class UpstoxAPIError(RuntimeError): pass
class UpstoxClient:
    def __init__(self):
        self.token=(os.getenv("UPSTOX_ANALYTICS_TOKEN") or os.getenv("UPSTOX_ACCESS_TOKEN") or "").strip()
        if not self.token: raise UpstoxAPIError("Set UPSTOX_ANALYTICS_TOKEN in GitHub Actions secrets.")
        self.session=requests.Session()
        self.session.headers.update({"Accept":"application/json","Authorization":f"Bearer {self.token}","User-Agent":"NSE-Swing-BUY-NOW/3.0"})
        self.calls_60=deque(); self.calls_1800=deque(); self.last=0.0
    def throttle(self):
        while True:
            now=time.monotonic()
            while self.calls_60 and now-self.calls_60[0]>=60:self.calls_60.popleft()
            while self.calls_1800 and now-self.calls_1800[0]>=1800:self.calls_1800.popleft()
            wait=max(.13-(now-self.last),0)
            if len(self.calls_60)>=430:wait=max(wait,60-(now-self.calls_60[0])+.2)
            if len(self.calls_1800)>=1750:wait=max(wait,1800-(now-self.calls_1800[0])+.2)
            if wait>0:time.sleep(wait);continue
            now=time.monotonic();self.calls_60.append(now);self.calls_1800.append(now);self.last=now;return
    def get(self,path,params=None,retries=4):
        for attempt in range(retries):
            self.throttle()
            try:
                r=self.session.get(BASE+path,params=params,timeout=30)
                if r.status_code==429 or r.status_code>=500:
                    if attempt+1<retries:time.sleep(min(2**attempt,12));continue
                r.raise_for_status(); payload=r.json()
                if payload.get("status")=="error":raise UpstoxAPIError(str(payload))
                return payload.get("data",payload)
            except requests.RequestException as e:
                if attempt+1>=retries:raise UpstoxAPIError(f"Upstox request error: {e}") from e
                time.sleep(min(2**attempt,12))
        raise UpstoxAPIError(f"Failed after retries: {path}")
    @staticmethod
    def load_nse_equities():
        r=requests.get(MASTER,timeout=45);r.raise_for_status()
        items=json.loads(gzip.decompress(r.content).decode("utf-8"));out=[];seen=set()
        for x in items:
            if x.get("segment")!="NSE_EQ" or x.get("instrument_type")!="EQ":continue
            key=x.get("instrument_key");symbol=x.get("trading_symbol")
            if not key or not symbol or key in seen:continue
            seen.add(key);out.append({"instrument_key":key,"symbol":symbol,"name":x.get("name") or x.get("short_name") or symbol,"isin":x.get("isin") or ""})
        if not out:raise UpstoxAPIError("No NSE_EQ equities in instrument master.")
        return sorted(out,key=lambda x:x["symbol"])
    def quotes(self,keys):
        out={}
        for i in range(0,len(keys),500):
            data=self.get("/v2/market-quote/quotes",{"instrument_key":",".join(keys[i:i+500])})
            if isinstance(data,dict):out.update(data)
        return out
    def daily_candles(self,key,start,end):
        data=self.get(f"/v3/historical-candle/{quote(key,safe='')}/days/1/{end}/{start}")
        rows=data.get("candles",[]) if isinstance(data,dict) else []
        return [{"date":x[0],"open":x[1],"high":x[2],"low":x[3],"close":x[4],"volume":x[5]} for x in rows if isinstance(x,(list,tuple)) and len(x)>=6]
    def intraday_candles(self,key,unit="minutes",interval="5"):
        data=self.get(f"/v3/historical-candle/intraday/{quote(key,safe='')}/{unit}/{interval}")
        rows=data.get("candles",[]) if isinstance(data,dict) else []
        return [{"date":x[0],"open":x[1],"high":x[2],"low":x[3],"close":x[4],"volume":x[5]} for x in rows if isinstance(x,(list,tuple)) and len(x)>=6]
    def historical_intraday_candles(self,key,start,end,unit="minutes",interval="5"):
        """Fetch prior-session intraday history; V3 allows one month for 1-15m candles."""
        data=self.get(f"/v3/historical-candle/{quote(key,safe='')}/{unit}/{interval}/{end}/{start}")
        rows=data.get("candles",[]) if isinstance(data,dict) else []
        return [{"date":x[0],"open":x[1],"high":x[2],"low":x[3],"close":x[4],"volume":x[5]} for x in rows if isinstance(x,(list,tuple)) and len(x)>=6]
    def fundamentals(self,isin):
        if not isin:return {}
        out={}
        for key,endpoint in {"ratios":"key-ratios","income":"income-statement","cash_flow":"cash-flow","balance":"balance-sheet"}.items():
            try:out[key]=self.get(f"/v2/fundamentals/{isin}/{endpoint}")
            except UpstoxAPIError as e:out[key]={"_error":str(e)}
        return out
    def news(self,keys):
        out={}
        for i in range(0,len(keys),30):
            data=self.get("/v2/news",{"category":"instrument_keys","instrument_keys":",".join(keys[i:i+30]),"page_number":1,"page_size":100})
            if isinstance(data,dict):out.update(data)
        return out
    def close(self):self.session.close()
