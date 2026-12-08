"""NSE BUY NOW swing scanner. Read-only; alerts only."""
import json, logging, math, os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
from upstox_client import UpstoxClient
from telegram_alerts import send_telegram_message, send_telegram_document

IST=ZoneInfo("Asia/Kolkata"); OUT="data"; CACHE=".cache/fundamentals.json"
MAX_CANDIDATES=int(os.getenv("MAX_INTRADAY_CANDIDATES","0")); MAX_BUYS=int(os.getenv("MAX_BUY_SIGNALS","10"))
MIN_TURNOVER=float(os.getenv("MIN_DAILY_TURNOVER_CRORE","3")); MIN_SCORE=float(os.getenv("MIN_BUY_SCORE","82"))
os.makedirs(OUT,exist_ok=True); os.makedirs(".cache",exist_ok=True)
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")

def num(x):
    try:
        v=float(str(x).replace(",","").replace("%","").strip())
        return v if math.isfinite(v) else None
    except (TypeError,ValueError): return None

def norm(x):
    import re
    return re.sub(r"[^a-z0-9]+","_",str(x).lower()).strip("_")

def metric(obj,labels):
    labels=[norm(x) for x in labels]; found=[]
    def walk(x):
        if isinstance(x,dict):
            for k,v in x.items():
                nk=norm(k)
                if nk in labels or any(len(a)>3 and a in nk for a in labels):
                    vals=v if isinstance(v,dict) else {"value":v}
                    for vk in ("value","current","current_value","ratio","amount","latest","percentage","percent"):
                        z=num(vals.get(vk))
                        if z is not None: found.append(z); break
                walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(obj); return found[0] if found else None

def growth(obj,terms):
    terms=[norm(x) for x in terms]; found=[]
    def walk(x,ctx=""):
        if isinstance(x,dict):
            for k,v in x.items():
                nk=norm(k); full=ctx+"_"+nk
                if any(t in full for t in terms) and any(t in nk for t in ("growth","change","yoy","percentage","percent")):
                    vals=v if isinstance(v,dict) else {"value":v}
                    for vk in ("value","percentage","percent","growth","change"):
                        z=num(vals.get(vk))
                        if z is not None: found.append(z); break
                walk(v,full)
        elif isinstance(x,list):
            for v in x:
                label=norm(v.get("name") or v.get("category") or v.get("metric") or "") if isinstance(v,dict) else ""
                walk(v,ctx+"_"+label)
    walk(obj); return found[0] if found else None

def fundamentals_score(raw):
    r,i,c,b=(raw.get("ratios",{}),raw.get("income",{}),raw.get("cash_flow",{}),raw.get("balance",{}))
    roce=metric(r,["roce","return_on_capital_employed"]); roe=metric(r,["roe","return_on_equity"])
    rev=growth(i,["revenue","sales","total_income"]); profit=growth(i,["net_profit","profit_after_tax","pat"])
    pe=metric(r,["pe_ratio","price_earnings","p_e","pe"]); sector_pe=metric(r,["sector_pe","sector_average_pe","sector_price_earnings","benchmark_pe"])
    ocf=metric(c,["operating_cash_flow","cash_from_operating_activities","net_cash_operating"])
    assets=metric(b,["total_assets"]); liabilities=metric(b,["total_liabilities"]); points=total=0.0
    def add(v,w,good,bad):
        nonlocal points,total
        if v is None:return
        total+=w; points+=w*(1 if v>=good else max(0,(v-bad)/(good-bad)) if v>bad else 0)
    add(roce,20,18,5); add(roe,15,15,5); add(rev,15,12,-5); add(profit,15,15,-5)
    if ocf is not None: total+=15; points+=15 if ocf>0 else 0
    if pe and sector_pe and pe>0 and sector_pe>0:
        ratio=pe/sector_pe; total+=10; points+=10*(1 if ratio<=.85 else .75 if ratio<=1.1 else .4 if ratio<=1.35 else 0)
    debt=None
    if assets and assets>0 and liabilities is not None:
        debt=liabilities/assets; total+=10; points+=10*(1 if debt<=.45 else .7 if debt<=.65 else .35 if debt<=.8 else 0)
    return {"fundamental_score":round(points/total*100,1) if total else None,"fundamental_coverage":round(total/100,2),
      "ROCE_pct":roce,"ROE_pct":roe,"Revenue_growth_pct":rev,"Net_profit_growth_pct":profit,"PE":pe,"Sector_PE":sector_pe,
      "Operating_cash_flow":ocf,"Liabilities_to_assets":round(debt,3) if debt is not None else None}

def frame(rows):
    d=pd.DataFrame(rows)
    if d.empty:return d
    d["date"]=pd.to_datetime(d.date,errors="coerce",utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    for k in ("open","high","low","close","volume"): d[k]=pd.to_numeric(d[k],errors="coerce")
    return d.dropna(subset=["date","open","high","low","close","volume"]).sort_values("date").drop_duplicates("date").reset_index(drop=True)

def daily_context(d):
    if len(d)<60:return None
    c,h,l=d.close,d.high,d.low
    e20=c.ewm(span=20,adjust=False).mean(); e50=c.ewm(span=50,adjust=False).mean()
    e200=c.ewm(span=200,adjust=False).mean() if len(d)>=200 else c.ewm(span=100,adjust=False).mean()
    delta=c.diff(); gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean()
    loss=-delta.clip(upper=0).ewm(alpha=1/14,adjust=False).mean()
    rsi=(100-100/(1+gain/loss.replace(0,np.nan))).fillna(50)
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.ewm(alpha=1/14,adjust=False).mean()
    w=d.set_index("date").close.resample("W-FRI").last().dropna(); w20=w.ewm(span=20,adjust=False).mean()
    last=d.iloc[-1]; p=float(last.close); peak=float(h.tail(60).max())
    correction=(p/peak-1)*100 if peak else 0
    return {"price":p,"atr":float(atr.iloc[-1]),"rsi_daily":float(rsi.iloc[-1]),"correction_pct":round(correction,2),
      "swing_high_60d":peak,"support_20d":float(l.tail(20).min()),"resistance_20d":float(h.tail(20).max()),
      "daily_trend":"BULLISH" if p>e50.iloc[-1] and e20.iloc[-1]>e50.iloc[-1] else "BEARISH",
      "weekly_trend":"BULLISH" if w.iloc[-1]>=w20.iloc[-1] else "BEARISH"}

def intraday_signal(rows,ctx,ltp):
    d=frame(rows)
    if len(d)<30 or not ctx:return None
    now=datetime.now(IST).replace(tzinfo=None)
    if (now-d.iloc[-1].date).total_seconds()<300:d=d.iloc[:-1]
    if len(d)<25:return None
    d["vol_avg"]=d.volume.shift(1).rolling(20).mean()
    d["prior_high"]=d.high.shift(1).rolling(20).max()
    d["prior_high6"]=d.high.shift(1).rolling(6).max()
    d["ema9"]=d.close.ewm(span=9,adjust=False).mean(); d["ema20"]=d.close.ewm(span=20,adjust=False).mean()
    x=d.iloc[-1]
    if pd.isna(x.vol_avg) or x.vol_avg<=0 or pd.isna(x.prior_high):return None
    vr=float(x.volume/x.vol_avg); close=float(x.close); atr=ctx["atr"]
    breakout=close>float(x.prior_high) and close>float(x.ema9)>float(x.ema20) and vr>=1.5
    if not breakout or ltp is None or ltp<=0:return None
    if ctx["weekly_trend"]=="BEARISH" and not (-20<=ctx["correction_pct"]<=-8):return None
    if (ltp-close)/max(atr,.01)>.35:return None
    entry=float(ltp); support=min(ctx["support_20d"],float(d.low.tail(12).min()))
    stop=max(support-.25*atr,entry-1.5*atr)
    if stop<=0 or stop>=entry:stop=entry-1.5*atr
    risk=entry-stop; resistance=ctx["resistance_20d"]
    t1=entry+max(1.5*risk,min(max(resistance-entry,0),2*risk))
    t2=entry+max(2.5*risk,min(max(resistance+.5*atr-entry,0),3*risk))
    t3=entry+max(3.5*risk,min(max(resistance+1.5*atr-entry,0),4*risk))
    score=45+(15 if ctx["daily_trend"]=="BULLISH" else 0)+(10 if ctx["weekly_trend"]=="BULLISH" else 0)
    score+=(10 if 40<=ctx["rsi_daily"]<=68 else 0)+(10 if vr>=2 else 5)+(10 if -20<=ctx["correction_pct"]<=-8 else 0)
    return {"signal_type":"CONFIRMED BREAKOUT BUY NOW","entry_price":round(entry,2),"stop_loss":round(stop,2),
      "target_1":round(t1,2),"target_2":round(t2,2),"target_3":round(t3,2),
      "target_1_pct":round((t1/entry-1)*100,2),"target_2_pct":round((t2/entry-1)*100,2),
      "target_3_pct":round((t3/entry-1)*100,2),"risk_pct":round((entry-stop)/entry*100,2),
      "volume_ratio_5m":round(vr,2),"breakout_level":round(float(x.prior_high),2),"signal_score":min(score,100),
      "correction_pct":ctx["correction_pct"],"rsi_daily":round(ctx["rsi_daily"],1),"weekly_trend":ctx["weekly_trend"],
      "daily_trend":ctx["daily_trend"],"reason":"Closed 5-minute candle broke prior 20-bar high with volume confirmation"}


def diagnose_intraday(rows,ctx,ltp):
    """Explain the existing strict BUY gate without changing its thresholds."""
    d=frame(rows)
    out={"intraday_rows_received":len(d),"intraday_rows_used":0,"status":"REJECTED","rejection_reasons":[]}
    if not ctx:
        out["rejection_reasons"].append("insufficient completed daily history (need at least 60 candles)")
        return out
    if len(d)<30:
        out["rejection_reasons"].append("insufficient 5-minute candle history (need at least 30 rows)")
        return out
    now=datetime.now(IST).replace(tzinfo=None)
    if not d.empty and (now-d.iloc[-1].date).total_seconds()<300:
        d=d.iloc[:-1]
        out["latest_5m_candle_removed_as_incomplete"]=True
    out["intraday_rows_used"]=len(d)
    if len(d)<25:
        out["rejection_reasons"].append("fewer than 25 completed 5-minute candles after removing incomplete candle")
        return out
    d["vol_avg"]=d.volume.shift(1).rolling(20).mean()
    d["prior_high"]=d.high.shift(1).rolling(20).max()
    d["ema9"]=d.close.ewm(span=9,adjust=False).mean()
    d["ema20"]=d.close.ewm(span=20,adjust=False).mean()
    x=d.iloc[-1]
    if pd.isna(x.vol_avg) or x.vol_avg<=0 or pd.isna(x.prior_high):
        out["rejection_reasons"].append("volume average or prior 20-bar high unavailable")
        return out
    vr=float(x.volume/x.vol_avg); close=float(x.close); ltp=num(ltp)
    out.update({"last_completed_5m_close":round(close,2),"ltp":ltp,
      "prior_20_bar_high":round(float(x.prior_high),2),"ema9_5m":round(float(x.ema9),2),
      "ema20_5m":round(float(x.ema20),2),"volume_ratio_5m":round(vr,2),
      "daily_rsi":round(ctx["rsi_daily"],1),"daily_trend":ctx["daily_trend"],
      "weekly_trend":ctx["weekly_trend"],"correction_pct":ctx["correction_pct"]})
    checks={
      "20-bar breakout":close>float(x.prior_high),
      "5m EMA alignment":close>float(x.ema9)>float(x.ema20),
      "5m volume >= 1.5x":vr>=1.5,
      "valid live price":ltp is not None and ltp>0,
      "not extended > 0.35 daily ATR":ltp is not None and ltp>0 and (ltp-close)/max(ctx["atr"],.01)<=.35,
      "weekly trend/correction filter":ctx["weekly_trend"]!="BEARISH" or -20<=ctx["correction_pct"]<=-8
    }
    out["checks"]=checks
    out["rejection_reasons"]=[name+" failed" for name,passed in checks.items() if not passed]
    out["status"]="TECHNICAL_PASS" if all(checks.values()) else "REJECTED"
    return out

def _run_scan():
    now=datetime.now(IST)
    # GitHub-hosted runners can start well after the scheduled cron time.
    # Permit post-close runs through 23:00 IST so a delayed 15:35 scan still executes.
    if now.weekday()>=5 or not (now.hour>9 or (now.hour==9 and now.minute>=15)) or now.hour>=23:
        logging.info("Outside NSE scan window (09:15–23:00 IST, weekdays)"); return
    # Create baseline reports immediately so artifacts exist even if an API call fails.
    pd.DataFrame().to_csv(os.path.join(OUT,"strong_buy_now.csv"),index=False)
    pd.DataFrame(columns=["symbol","name","ltp","status","signal_score","reason"]).to_csv(
        os.path.join(OUT,"watchlist.csv"),index=False,encoding="utf-8-sig")
    with open(os.path.join(OUT,"scan_diagnostics.json"),"w",encoding="utf-8") as f:
        json.dump({"timestamp_ist":now.isoformat(),"status":"RUNNING","note":"Scan started; final diagnostics will replace this file."},f,indent=2)
    client=UpstoxClient()
    try:
        try:
            with open(CACHE,encoding="utf-8") as f: cache=json.load(f)
        except (OSError,ValueError): cache={}
        universe=client.load_nse_equities()
        quotes=client.quotes([x["instrument_key"] for x in universe])
        by_key={x["instrument_key"]:x for x in universe}; by_symbol={x["symbol"]:x for x in universe}; active=[]
        for key,q in quotes.items():
            if not isinstance(q,dict):continue
            sym=q.get("symbol") or str(key).split(":")[-1]; stock=by_key.get(key) or by_symbol.get(sym)
            if not stock:continue
            ltp=num(q.get("last_price")); vol=num(q.get("volume")); ohlc=q.get("ohlc") or {}; prev=num(ohlc.get("close"))
            if not ltp or not vol or ltp<=0 or vol<=0 or not prev or prev<=0:continue
            turnover=ltp*vol/1e7
            if turnover<MIN_TURNOVER:continue
            change=(ltp/prev-1)*100
            if abs(change)>=.6 or turnover>=15: active.append({**stock,"ltp":ltp,"turnover_crore":turnover,"change_pct":change})
        active.sort(key=lambda x:(abs(x["change_pct"]),x["turnover_crore"]),reverse=True)
        pool=active if MAX_CANDIDATES<=0 else active[:MAX_CANDIDATES]; logging.info("Universe=%d liquid active candidates=%d (candidate cap=%s)",len(universe),len(pool),"NONE" if MAX_CANDIDATES<=0 else MAX_CANDIDATES)
        signals=[]; candidate_diagnostics=[]; watchlist=[]
        for s in pool:
            try:
                daily=frame(client.daily_candles(s["instrument_key"],(now.date()-timedelta(days=420)).isoformat(),now.date().isoformat()))
                # Use completed daily candles only; never let today's partial candle distort trend/ATR.
                if not daily.empty: daily=daily[daily["date"].dt.date < now.date()].reset_index(drop=True)
                ctx=daily_context(daily)
                intraday=client.intraday_candles(s["instrument_key"],"minutes","5") if ctx else []
                diag=diagnose_intraday(intraday,ctx,s["ltp"])
                diag.update({"symbol":s["symbol"],"name":s["name"],"ltp":s["ltp"],"turnover_crore":round(s["turnover_crore"],2),
                  "daily_candles_completed":len(daily),"daily_history_status":"OK" if ctx else "INSUFFICIENT"})
                candidate_diagnostics.append(diag)
                if diag["status"]=="TECHNICAL_PASS":
                    sig=intraday_signal(intraday,ctx,s["ltp"])
                    if sig:
                        signals.append({**s,**ctx,**sig})
                        watchlist.append({"symbol":s["symbol"],"name":s["name"],"ltp":s["ltp"],"status":"TECHNICAL_SETUP_PENDING_FUNDAMENTALS",
                          "signal_score":sig["signal_score"],"reason":"Technical gate passed; fundamental and combined-score checks pending"})
                elif ctx and ctx["daily_trend"]=="BULLISH" and ctx["rsi_daily"]>=40:
                    watchlist.append({"symbol":s["symbol"],"name":s["name"],"ltp":s["ltp"],"status":"WATCH_ONLY",
                      "signal_score":"","reason":"; ".join(diag["rejection_reasons"]) or "Technical setup not confirmed"})
            except Exception as e:
                logging.warning("%s candle analysis failed: %s",s["symbol"],str(e)[:160])
                candidate_diagnostics.append({"symbol":s["symbol"],"name":s["name"],"ltp":s["ltp"],"status":"DATA_ERROR",
                  "rejection_reasons":["candle analysis/API error: "+str(e)[:180]]})
        signals.sort(key=lambda x:(x["signal_score"],x["turnover_crore"]),reverse=True)
        final=[]
        for s in signals[:MAX_BUYS*2]:
            isin=s.get("isin",""); cached=cache.get(isin,{})
            if not cached or cached.get("cached_date","")<(date.today()-timedelta(days=7)).isoformat():
                try:
                    cached=client.fundamentals(isin); cached["cached_date"]=date.today().isoformat(); cache[isin]=cached
                except Exception as e: logging.warning("%s fundamentals unavailable: %s",s["symbol"],str(e)[:120]); continue
            f=fundamentals_score(cached)
            if f["fundamental_score"] is None or f["fundamental_coverage"]<.45:continue
            if s["signal_score"]<MIN_SCORE or s["risk_pct"]>5:continue
            if s["weekly_trend"]=="BEARISH" and not (-20<=s["correction_pct"]<=-8):continue
            combined=.65*s["signal_score"]+.35*f["fundamental_score"]
            if combined>=MIN_SCORE: final.append({**s,**f,"combined_score":round(combined,1)})
        final.sort(key=lambda x:x["combined_score"],reverse=True); final=final[:MAX_BUYS]
        with open(CACHE,"w",encoding="utf-8") as f: json.dump(cache,f,ensure_ascii=False)
        cols=["rank","action","symbol","name","date","scan_time_ist","signal_type","news_count_7d","news_headlines","news_status","entry_price","stop_loss","target_1","target_2","target_3",
          "target_1_pct","target_2_pct","target_3_pct","risk_pct","combined_score","signal_score","fundamental_score","fundamental_coverage",
          "correction_pct","swing_high_60d","support_20d","resistance_20d","rsi_daily","volume_ratio_5m","breakout_level","daily_trend",
          "weekly_trend","turnover_crore","ROCE_pct","ROE_pct","Revenue_growth_pct","Net_profit_growth_pct","PE","Sector_PE",
          "Operating_cash_flow","Liabilities_to_assets","reason"]
        rows=[]
        for i,s in enumerate(final,1):
            row={k:s.get(k) for k in cols if k not in ("rank","action")}; row.update(rank=i,action="BUY NOW",date=now.date().isoformat(),scan_time_ist=now.isoformat()); rows.append(row)
        path=os.path.join(OUT,"strong_buy_now.csv"); pd.DataFrame(rows,columns=cols).to_csv(path,index=False,encoding="utf-8-sig")
        msg=f"🇮🇳 NSE SWING SCANNER | {now:%d %b %Y %H:%M IST}\nUniverse: {len(universe)} | Liquid candidates: {len(pool)} | Qualified BUY NOW: {len(final)}"
        if final:
            for i,s in enumerate(final,1):
                msg+=f"\n\n🟢 BUY NOW #{i} {s['symbol']} | ₹{s['entry_price']:.2f} | Score {s['combined_score']:.1f}/100"
                msg+=f"\nSL ₹{s['stop_loss']:.2f} | T1 ₹{s['target_1']:.2f} | T2 ₹{s['target_2']:.2f} | T3 ₹{s['target_3']:.2f}"
                msg+=f"\nCorrection {s['correction_pct']:.1f}% | 5m volume {s['volume_ratio_5m']:.2f}x | Risk {s['risk_pct']:.2f}%"
        else: msg+="\n\n⚪ NO STRONG BUY NOW SETUP. No forced picks."
        msg+="\n\nResearch alert only. No orders are placed. Check live price/liquidity before acting."
        message_sent=send_telegram_message(msg)
        if not message_sent: logging.error("Telegram text alert was not delivered; check bot token/chat ID and bot permissions.")
        document_sent=send_telegram_document(path,"Top qualified BUY NOW signals with calculated T1/T2/T3.") if final else False
        if final and not document_sent: logging.error("Telegram CSV attachment was not delivered.")
        pd.DataFrame(watchlist,columns=["symbol","name","ltp","status","signal_score","reason"]).to_csv(
            os.path.join(OUT,"watchlist.csv"),index=False,encoding="utf-8-sig")
        rejection_counts={}
        for item in candidate_diagnostics:
            for reason in item.get("rejection_reasons",[]):
                rejection_counts[reason]=rejection_counts.get(reason,0)+1
        with open(os.path.join(OUT,"scan_diagnostics.json"),"w",encoding="utf-8") as f:
            json.dump({"timestamp_ist":now.isoformat(),"universe":len(universe),"liquid_candidates":len(pool),
              "technical_signals":len(signals),"final_buy_now":len(final),"watchlist_count":len(watchlist),
              "rejection_reason_counts":rejection_counts,"candidates":candidate_diagnostics,
              "telegram_message_sent":message_sent,"telegram_csv_sent":document_sent},f,indent=2)
    finally: client.close()

def main():
    try:
        _run_scan()
    except Exception as e:
        logging.exception("Scanner failed")
        now=datetime.now(IST)
        error=str(e)[:500]
        try:
            with open(os.path.join(OUT,"scan_diagnostics.json"),"w",encoding="utf-8") as f:
                json.dump({"timestamp_ist":now.isoformat(),"status":"ERROR","error":error},f,indent=2)
        except Exception:
            logging.exception("Could not write failure diagnostics")
        try:
            sent=send_telegram_message(
                f"⚠️ NSE SWING SCANNER FAILED | {now:%d %b %Y %H:%M IST}\n"
                f"Error: {error}\nPlease check the GitHub Actions run. No BUY recommendation was generated."
            )
            logging.info("Telegram failure notification delivered=%s",sent)
        except Exception:
            logging.exception("Telegram failure notification failed")
        raise

if __name__=="__main__": main()
