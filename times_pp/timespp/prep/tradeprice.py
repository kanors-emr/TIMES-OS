# SPDX-License-Identifier: GPL-3.0-or-later
"""Exogenous trade taken from an earlier run: its flows fixed ($SET GDX_IREBND <run>) and its prices
($SET GDX_IPRIC <run>), init_ext.vda 137-156 and bnd_ire.vda.

A model cut out of a larger one (some regions of it) trades with the regions left out through exogenous trade
processes.  For the trade flows that were endogenous in the larger run (RPC_IREIO(..,'IN') there) and are not
endogenous here, TIMES fixes them at the flows PAR_IRE of that run (GDX_IREBND) and prices them at its marginal prices
PAR_IPRIC (GDX_IPRIC), period by period.

    init_ext.vda 137-156
      SET PREMILE(ALLYEAR);
      $KILL PAR_IRE PAR_IPRIC
      $IF NOT SET GDX_IREBND $GOTO IFPRICE
      $IF NOT EXIST %GDXPATH%%GDX_IREBND%.GDX $GOTO IFPRICE
      $GDXIN %GDXPATH%%GDX_IREBND%
      $LOAD RPC_IREIN=RPC_IREIO PREMILE=MILESTONYR PAR_IRE
      $IFI %GDX_IREBND%==%GDX_IPRIC% $GOTO LOAD2
      $GDXIN
      $LABEL IFPRICE
      $IF NOT SET GDX_IPRIC $GOTO FINISH
      $IF NOT EXIST %GDXPATH%%GDX_IPRIC%.GDX $GOTO FINISH
      $GDXIN %GDXPATH%%GDX_IPRIC%
      $LABEL LOAD2 LOAD RPC_IREIN=RPC_IREIO PREMILE=MILESTONYR PAR_IPRIC
      $GDXIN
      $LABEL FINISH
      * Remove originally exogenous trade flows
      PAR_IRE(R,LL,T,P,C,S,IE)$RPC_IREIN(R,P,C,IE,'OUT') = 0;
      PAR_IPRIC(R,T,P,C,TS,IE)$RPC_IREIN(R,P,C,IE,'OUT') = 0;
      RPC_IREIN(R,P,C,IE,'OUT') = NO;

$LOAD takes the records whose labels are in the domains declared (RPC_IREIN(R,P,C,IE,IO), PREMILE(ALLYEAR),
PAR_IRE(R,ALLYEAR,ALLYEAR,P,C,S,IMPEXP), PAR_IPRIC(R,YEAR,P,C,TS,IE)) and leaves the others out.  The line of LOAD2
loads (GAMS reads the rest of the $LABEL line as a $LOAD).  With the two switches naming two runs, RPC_IREIN and
PREMILE hold the records of both files: under $ONMULTI (initsys.mod) a second $LOAD of a symbol adds to its records.

Which file is read.  TIMES reads %GDXPATH%<run>.GDX, the GDX file of the earlier run.  A run of this implementation
writes the same symbols into its solution point <run>_p.parquet (times_rpt/timesrpt/results.py), with the mark of the
run.  A run compared with TIMES in GAMS reads what GAMS reads, the GDX file (refpoint.from_gams()).  A run on its own
reads the Parquet file of this implementation where there is one (where TIMES looks, then where the earlier run left
it: refpoint.find), else the GDX file where TIMES looks.  When neither is there, the switch does nothing, as in TIMES
($IF NOT EXIST .. $GOTO), and the log says so.  A run of this implementation writes the trade results only when its
run file saves the solution point (SPOINT, results.spoint_saves): a point without them is passed over, and the log
and the report say to solve that run again with $SET SPOINT 1.
"""
import os
import re

from ..engine import DB
from ..controls import given
from .. import refpoint

SWITCHES = ("GDX_IREBND", "GDX_IPRIC")
# the symbols a later run reads (init_ext.vda 143, 150), written by a run of this implementation (results.py)
SYMBOLS = ("RPC_IREIO", "MILESTONYR", "PAR_IRE", "PAR_IPRIC")


NO_TRADE = "without the trade results, which a run writes only with $SET SPOINT 1: not read"


def _again(name):
    return f"To read the results of this implementation, solve run {name} again with $SET SPOINT 1."


class NeedsGdx(Exception):
    """A file named by GDX_IREBND or GDX_IPRIC is there only as a GDX file, and the GDX reader is not installed."""


def wanted(env):
    """The switches the run file sets: {switch: run name}."""
    return {k: given(env, k) for k in SWITCHES if given(env, k)}


def has_trade(path):
    """A Parquet file of this implementation has the trade results when it has MILESTONYR (results.py writes them
    together); a GDX file of a run of TIMES has them always."""
    if not path.lower().endswith(refpoint.EXT):
        return True
    import duckdb
    con = duckdb.connect()
    try:
        return con.execute(f"select 1 from read_parquet('{refpoint._q(path)}') where symbol = 'MILESTONYR' limit 1").fetchone() is not None
    finally:
        con.close()


def source(db, name):
    """(path, looked): the file the run reads for the earlier run `name`, or None, and the files passed over."""
    d, stem = refpoint.locate(refpoint.run_folder(db), name)
    cands = [(d, stem), (d, stem + "_p")]
    if refpoint.from_gams():
        if refpoint.no_gdx():                         # (the comparison: the run reads the Parquet file, GAMS the GDX)
            p, looked = refpoint.find(cands)
            if p is not None and not has_trade(p):
                return None, looked + [f"{p} ({NO_TRADE})"]
            return p, looked
        p = refpoint._exists(d, stem + ".gdx")
        return p, ([] if p else [f"{os.path.join(d, stem + '.gdx')} (not there)"])
    looked = []
    for dd, s, run in [(dd, s, None) for dd, s in cands] + refpoint.elsewhere([s for _, s in cands]):
        p = refpoint._exists(dd, s + refpoint.EXT)
        if p is None:
            looked.append(f"{os.path.join(dd, s + refpoint.EXT)} (not there)")
        elif not refpoint._ours(p):
            looked.append(f"{p} (not written by this implementation: not read)")
        elif run is not None and (refpoint._mark_run(p) or "").lower() != run.lower():
            looked.append(f"{p} (written by run {refpoint._mark_run(p)}, not {run}: not read)")
        elif not has_trade(p):
            looked.append(f"{p} ({NO_TRADE})")
        else:
            return p, looked
    g = refpoint._exists(d, stem + ".gdx")
    if g is not None:
        return g, looked
    return None, looked + [f"{os.path.join(d, stem + '.gdx')} (not there)"]


def _read(path, names):
    """{name: rows} of the sets and parameters `names` of a results file: label tuples, a parameter with its value
    last (EPS as 0).  A GDX file without the GDX reader: NeedsGdx."""
    if path.lower().endswith(refpoint.EXT):
        got = refpoint.read(path, names)
        out = {}
        for n in names:
            kind, rows = got.get(n.upper(), (None, []))
            out[n] = [tuple(r[:-1]) for r in rows] if kind == "parameter" else [tuple(r[:-2]) for r in rows]
        return out
    gt, d = refpoint.gdx_library()
    if gt is None:
        raise NeedsGdx(f"{path} is a GDX file, and the GDX reader is not installed ({d}): "
                       'pip install "times-os[gdx]", or solve the earlier run with TIMES-OS, which writes the same '
                       f"results in {os.path.splitext(os.path.basename(path))[0]}_p{refpoint.EXT}")
    c = gt.Container(system_directory=d)
    have = refpoint._gdx_names(path, gt, d)
    c.read(path, symbols=[n for n in names if n in have])
    out = {}
    for n in names:
        s = c.data.get(n)
        if s is None or s.records is None or len(s.records) == 0:
            out[n] = []
            continue
        df = s.records
        labels = [df.iloc[:, i].astype(str).tolist() for i in range(s.dimension)]
        if isinstance(s, gt.Parameter):
            vals = refpoint._plain(df["value"].to_numpy(), gt)
            out[n] = [tuple(lab[i] for lab in labels) + (vals[i],) for i in range(len(df))]
        else:
            out[n] = [tuple(lab[i] for lab in labels) for i in range(len(df))]
    return out


def _stop(db, name, switch, e):
    """The run stops: the run file names a GDX file the run cannot read (the run file's line of the switch)."""
    from ..gamsdata import InputError
    src = getattr(db, "run_src", None) or "the run file"
    line, text = 0, ""
    try:
        with open(os.path.join(getattr(db, "case_dir", None) or ".", src), encoding="latin-1") as f:
            for i, t in enumerate(f, 1):
                if re.match(rf"(?i)^\s*\$\s*SET(GLOBAL|LOCAL)?\s+{switch}\b", t):
                    line, text = i, t
    except OSError:
        pass
    raise InputError(src, line, text, f"{switch} {name}: {e}")


def load(db: DB):
    """init_ext.vda 137-156: the flows (PAR_IRE) and prices (PAR_IPRIC) of the earlier runs named, with the trade
    endogenous there (RPC_IREIN) and their periods (PREMILE).  None when no file is loaded ($IF NOT DEFINED PREMILE)."""
    want = wanted(db.env)
    if not want:
        return None
    U = str.upper
    files = {}
    for k, name in want.items():
        path, looked = source(db, name)
        bare = [x for x in looked if NO_TRADE in x]          # (points of this implementation without the trade results)
        if path is None:
            print(f"  {k} {name}: no results of a run of that name, the switch does nothing, as in TIMES "
                  f"(init_ext.vda: $IF NOT EXIST .. $GOTO). Looked for: {'; '.join(looked)}" + (f". {_again(name)}" if bare else ""))
            db.trade_not_found = getattr(db, "trade_not_found", []) + [
                {"switch": k, "run": name, "looked": looked, **({"hint": _again(name)} if bare else {})}]
        elif bare:
            print(f"  {k} {name}: passed over {'; '.join(bare)}. Read instead: {path}. {_again(name)}")
        files[k] = path
    loads = []                         # [(switch, file, the parameter it gives)], in the order of init_ext.vda
    if files.get("GDX_IREBND"):
        loads.append(("GDX_IREBND", files["GDX_IREBND"], "PAR_IRE"))
        # --- $IFI %GDX_IREBND%==%GDX_IPRIC% $GOTO LOAD2         (the same file gives the prices)
        if "GDX_IPRIC" in want and U(want["GDX_IREBND"]) == U(want["GDX_IPRIC"]):
            loads.append(("GDX_IPRIC", files["GDX_IREBND"], "PAR_IPRIC"))
            files["GDX_IPRIC"] = None
    if files.get("GDX_IPRIC"):
        loads.append(("GDX_IPRIC", files["GDX_IPRIC"], "PAR_IPRIC"))
    if not loads:
        return None
    canon = lambda sql: {U(str(x)): x for (x,) in db.q(sql)}
    R, P, C, S, Y = (canon(f'select * from "{n}"') for n in ("REG", "PRC", "COM", "ALL_TS", "ALLYEAR"))
    irein, premile, par = set(), set(), {"PAR_IRE": {}, "PAR_IPRIC": {}}
    for k, path, p in loads:
        try:
            got = _read(path, ["RPC_IREIO", "MILESTONYR", p])
        except NeedsGdx as e:
            _stop(db, want[k], k, e)
        both = [x for x in loads if x[1] == path]
        if both[0][0] == k:
            refpoint.note_read(db, path, " and ".join(f"{x[0]} {want[x[0]]}" for x in both) + ": the trade " +
                               ("flows and prices" if len(both) == 2 else "flows" if p == "PAR_IRE" else "prices") +
                               " of an earlier run (bnd_ire.vda)")
        # --- $LOAD RPC_IREIN=RPC_IREIO PREMILE=MILESTONYR PAR_IRE / PAR_IPRIC   (the records inside the domains)
        irein |= {(R[U(r)], P[U(p_)], C[U(c)], U(ie), U(io)) for r, p_, c, ie, io in got["RPC_IREIO"]
                  if U(r) in R and U(p_) in P and U(c) in C and U(ie) in ("IMP", "EXP") and U(io) in ("IN", "OUT")}
        premile |= {Y[U(y)] for (y,) in got["MILESTONYR"] if U(y) in Y}
        if p == "PAR_IRE":
            par[p] = {(R[U(r)], Y[U(v)], Y[U(t)], P[U(p_)], C[U(c)], S[U(s)], U(ie)): val
                      for r, v, t, p_, c, s, ie, val in got[p]
                      if U(r) in R and U(v) in Y and U(t) in Y and U(p_) in P and U(c) in C and U(s) in S and U(ie) in ("IMP", "EXP")}
        else:
            par[p] = {(R[U(r)], Y[U(y)], P[U(p_)], C[U(c)], S[U(s)], U(ie)): val for r, y, p_, c, s, ie, val in got[p]
                      if U(r) in R and U(y) in Y and U(p_) in P and U(c) in C and U(s) in S and U(ie) in ("IMP", "EXP")}
    # --- PAR_IRE(R,LL,T,P,C,S,IE)$RPC_IREIN(R,P,C,IE,'OUT') = 0;  PAR_IPRIC(R,T,P,C,TS,IE)$RPC_IREIN(R,P,C,IE,'OUT') = 0;
    #     RPC_IREIN(R,P,C,IE,'OUT') = NO;
    out = {x[:4] for x in irein if x[4] == "OUT"}
    par["PAR_IRE"] = {x: v for x, v in par["PAR_IRE"].items() if (x[0], x[3], x[4], x[6]) not in out}
    par["PAR_IPRIC"] = {x: v for x, v in par["PAR_IPRIC"].items() if (x[0], x[2], x[3], x[5]) not in out}
    irein = {x for x in irein if x[4] != "OUT"}
    return {"irein": irein, "premile": premile, "ire": par["PAR_IRE"], "ipric": par["PAR_IPRIC"],
            "files": sorted({x[1] for x in loads})}


def bnd_ire(db: DB):
    """bnd_ire.vda (equ_ext.vda 67: $IF DEFINED PREMILE): the trade of the earlier run, fixed and priced.  The flow
    bounds of RPC_AIRE processes (FLO_BND) and the prices (OBJ_IPRIC) are set here, before bndmain.mod reads FLO_BND;
    the bounds of %VAR%_IRE are kept in db.trade_fix and set by fix_ire (called by bounds.variable_bounds at the place
    of eqmain.mod, after the bounds of mod_vars.mod)."""
    db.trade_fix = None
    got = load(db)
    if got is None:
        return
    T = [y for (y,) in db.q("select y from MILESTONYR order by yv(y)")]
    Ts = set(T)
    premile = got["premile"]
    # --- RPC_IREIN(RPC_IREIO) = NO;
    irein = got["irein"] - set(db.q("select r, p, c, ie, io from RPC_IREIO"))
    inn = {x[:4] for x in irein if x[4] == "IN"}
    # --- PAR_IRE(R,V,T,P,C,TS,IE)$(NOT RPC_IREIN(R,P,C,IE,'IN')) = 0;
    #     PAR_IPRIC(R,T,P,C,TS,IE)$(NOT RPC_IREIN(R,P,C,IE,'IN')) = 0;
    ire = {x: v for x, v in got["ire"].items() if (x[0], x[3], x[4], x[6]) in inn}
    ipric = {x: v for x, v in got["ipric"].items() if (x[0], x[2], x[3], x[5]) in inn}
    db.x("create or replace temp table t_irein (r VARCHAR, p VARCHAR, c VARCHAR, ie VARCHAR)")
    db.insert_rows("t_irein", sorted(inn))
    aire = set(db.q("select r, p, c from RPC_AIRE")) if "RPC_AIRE" in db.sym else set()
    db.x("create or replace temp table t_parire (r VARCHAR, v VARCHAR, t VARCHAR, p VARCHAR, c VARCHAR, s VARCHAR, ie VARCHAR, value DOUBLE)")
    db.insert_rows("t_parire", sorted(x + (v,) for x, v in ire.items()))
    db.x("create or replace temp table t_premile (y VARCHAR)")
    db.insert_rows("t_premile", sorted((y,) for y in premile))
    fix = []                           # %VAR%_IRE.FX: (r, v, t, p, c, s, ie, value), in the order of the statements
    flo_bnd = {}                       # FLO_BND(R,T,P,C,TS,'FX') assigned
    # --- PARAMETER FLO_IRE(R,LL,P,C,S,IE);
    #     IF(CARD(PAR_IRE),
    #      %VAR%_IRE.FX(RTP_VINTYR(R,V,PREMILE(T),P),C,TS,IE%SWD%)$(((NOT RPC_AIRE(R,P,C))*RPCS_VAR(R,P,C,TS))$RPC_IREIN(R,P,C,IE,'IN')) =
    #        EPS+PAR_IRE(R,V,T,P,C,TS,IE);
    #      LOOP(IE,FLO_BND(R,PREMILE(T),P,C,TS,'FX')$((RPC_AIRE(R,P,C)*RTPCS_VARF(R,T,P,C,TS))$RPC_IREIN(R,P,C,IE,'IN')) =
    #        EPS+SUM(RTP_VINTYR(R,V,T,P),PAR_IRE(R,V,T,P,C,TS,IE)));
    #     );
    #     (%SWD% with STAGES YES: ',WW', every SOW; stochastic.bounds gives the bounds of B_VAR_IRE to the SOW of each
    #      period, the columns there are)
    if ire:
        fix += db.q("""select k.r, k.y, k.y2, k.p, x.c, x.s, i.ie, coalesce(a.value, 0)
                       from RTP_VINTYR k join t_premile m on m.y = k.y2
                       join RPCS_VAR x on x.r = k.r and x.p = k.p
                       join t_irein i on i.r = k.r and i.p = k.p and i.c = x.c
                       left join t_parire a on a.r = k.r and a.v = k.y and a.t = k.y2 and a.p = k.p and a.c = x.c
                                           and a.s = x.s and a.ie = i.ie
                       where not in_RPC_AIRE(k.r, k.p, x.c)
                       order by k.r, k.y, k.y2, k.p, x.c, x.s, i.ie""")
        for ie in ("IMP", "EXP"):
            for r, t, p, c, s, v in db.q(f"""
                    select f.r, f.y, f.p, f.c, f.s,
                           coalesce((select sum(a.value) from RTP_VINTYR k join t_parire a on a.r = k.r and a.v = k.y
                                     and a.t = k.y2 and a.p = k.p and a.c = f.c and a.s = f.s and a.ie = '{ie}'
                                     where k.r = f.r and k.y2 = f.y and k.p = f.p), 0)
                    from RTPCS_VARF f join t_premile m on m.y = f.y
                    join t_irein i on i.r = f.r and i.p = f.p and i.c = f.c and i.ie = '{ie}'
                    where in_RPC_AIRE(f.r, f.p, f.c)"""):
                flo_bnd[(r, t, p, c, s)] = v
    # --- OPTION CLEAR=FIL; LOOP(T$(NOT PREMILE(T)),FIL(TT)$YK(TT,T) = YES);
    missing = [t for t in T if t not in premile]
    fil = set()
    if missing:
        fil = {y for (y,) in db.q(f"select distinct y from YK where y2 in ({', '.join(repr(t) for t in missing)})")}
    if fil:
        ipric = _fil(db, ire, ipric, inn, aire, premile, fil, T, fix, flo_bnd)
    if flo_bnd:
        db.x("create or replace temp table t_flobnd (r VARCHAR, y VARCHAR, p VARCHAR, cg VARCHAR, s VARCHAR, l VARCHAR, value DOUBLE)")
        db.insert_rows("t_flobnd", sorted(x + ("FX", v) for x, v in flo_bnd.items()))
        db.put("FLO_BND", "select r, y, p, cg, s, l, value from t_flobnd", zero="eps")
    db.trade_fix = fix
    db.trade_prices = {"files": got["files"], "flows_fixed": len(fix), "flow_bounds": len(flo_bnd),
                       "prices": sum(1 for x in ipric if x[1] in Ts), "periods_not_in_the_earlier_run": missing}
    print(f"  bnd_ire.vda: {len(fix)} trade flows fixed, {len(flo_bnd)} flow bounds of aggregated trade, "
          f"{db.trade_prices['prices']} trade prices from the earlier run"
          + (f" (periods it does not have: {', '.join(missing)})" if missing else ""))
    # --- LOOP(T$CARD(PAR_IPRIC),
    #       OBJ_IPRIC(R,Y_EOH,P,C,TS,IE,CUR)$(PERIODYR(T,Y_EOH)$RPCS_VAR(R,P,C,TS)$RPC_IREIN(R,P,C,IE,'IN')) =
    #         PAR_IPRIC(R,T,P,C,TS,IE));
    #     (an assignment with =: where the price of the earlier run is 0, the price of this run goes; EPS stays EPS.
    #      CUR is free in the statement, every currency declared; the objective reads the prices of the currencies
    #      of the region, RDCUR(R,CUR) (eqobjvar.mod 54-55), and only those are written)
    if not ipric:
        return
    db.x("create or replace temp table t_ipric (r VARCHAR, y VARCHAR, p VARCHAR, c VARCHAR, s VARCHAR, ie VARCHAR, value DOUBLE)")
    db.insert_rows("t_ipric", sorted(x + (v,) for x, v in ipric.items() if x[1] in Ts))
    db.remove("OBJ_IPRIC", where="""in_Y_EOH(y) and in_RPCS_VAR(r,p,c,s)
                   and exists(select 1 from PERIODYR q where q.y2=OBJ_IPRIC.y and in_MILESTONYR(q.y))
                   and exists(select 1 from t_irein i where i.r=OBJ_IPRIC.r and i.p=OBJ_IPRIC.p and i.c=OBJ_IPRIC.c and i.ie=OBJ_IPRIC.ie)""")
    db.put("OBJ_IPRIC", """select a.r, q.y2 as y, a.p, a.c, a.s, a.ie, u.cur, a.value
                           from t_ipric a join PERIODYR q on q.y=a.y join RDCUR u on u.r=a.r
                           where in_Y_EOH(q.y2) and in_RPCS_VAR(a.r,a.p,a.c,a.s)
                             and exists(select 1 from t_irein i where i.r=a.r and i.p=a.p and i.c=a.c and i.ie=a.ie)""", zero="eps")


def _fil(db, ire, ipric, inn, aire, premile, fil, T, fix, flo_bnd):
    """bnd_ire.vda 19-35: the periods of this run that the earlier run does not have (FIL: the years from the first of
    them on), their flows and prices inter- and extrapolated over the years from those of the earlier run (fillcost).
    Returns PAR_IPRIC so filled.

      * Calculate total flows at milestone years
      FLO_IRE(R,PREMILE,P,C,TS,IE)$(RPCS_VAR(R,P,C,TS)$RPC_IREIN(R,P,C,IE,'IN')) =
         SUM(YK(PREMILE,LL)$PAR_IRE(R,LL,PREMILE,P,C,TS,IE),PAR_IRE(R,LL,PREMILE,P,C,TS,IE))+EPS;
      DM_YEAR(PREMILE) = YES;
      $BATINCLUDE fillcost FLO_IRE R 'P,C,TS,IE' ",'0'" FIL CARD(FIL) '' '' FLO_IRE X_IREFLO
      $BATINCLUDE fillcost PAR_IPRIC R 'P,C,TS,IE' ",'0'" FIL CARD(FIL) '' '' PAR_IPRIC X_IREFLO
      * Set bounds for T not in sync with PREMILE
      LOOP(IE$CARD(FIL),TRACKPC(R,P,C)$((RPC_AIRE(R,P,C)+PRC_VINT(R,P))$RPC_IREIN(R,P,C,IE,'IN')) = YES);
      %VAR%_IRE.FX(RTP_VINTYR(R,FIL(T),T,P),C,TS,IE%SWD%)$(((NOT TRACKPC(R,P,C))*RPCS_VAR(R,P,C,TS))$RPC_IREIN(R,P,C,IE,'IN')) =
          EPS+FLO_IRE(R,T,P,C,TS,IE);
      * Remove TRACKPC with either IMP or EXP internal, as FLO_BND will be applied to the SUM
      LOOP(IE,TRACKPC(R,P,C)$((NOT RPC_IREIN(R,P,C,IE,'IN'))$RPC_IRE(R,P,C,IE)) = NO);
      FLO_BND(R,FIL(T),P,C,TS,'FX')$((RPC_AIRE(R,P,C)*RTPCS_VARF(R,T,P,C,TS))$TRACKPC(R,P,C)) =
           EPS+SUM(RPC_IREIN(R,P,C,IE,'IN'),FLO_IRE(R,T,P,C,TS,IE));
      OPTION CLEAR=TRACKPC,CLEAR=FLO_IRE;

    fillcost with these arguments (fillcost.gms, prep/costs.py): the records on DM_YEAR are the points, linear between
    two of them, the first and the last carried backward and forward without limit, written on the years of FIL ($=)."""
    from .costs import fillcost
    rpcs = {}
    for r, p, c, s in db.q("select r, p, c, s from RPCS_VAR"):
        rpcs.setdefault((r, p, c), []).append(s)
    # --- FLO_IRE(R,PREMILE,P,C,TS,IE)$(RPCS_VAR(R,P,C,TS)$RPC_IREIN(R,P,C,IE,'IN')) =
    #        SUM(YK(PREMILE,LL)$PAR_IRE(R,LL,PREMILE,P,C,TS,IE),PAR_IRE(R,LL,PREMILE,P,C,TS,IE))+EPS;
    yk = set(db.q("select y, y2 from YK"))
    sums = {}
    for (r, v, t, p, c, s, ie), val in ire.items():
        if t in premile and (t, v) in yk and val:
            sums[(r, t, p, c, s, ie)] = sums.get((r, t, p, c, s, ie), 0.0) + val
    flo = {(r, t, p, c, s, ie): sums.get((r, t, p, c, s, ie), 0.0)
           for (r, p, c, ie) in inn for s in rpcs.get((r, p, c), ()) for t in premile}     # (+EPS: a record of 0 is EPS)
    # --- DM_YEAR(PREMILE) = YES;
    db.add("DM_YEAR", "select y from t_premile")
    db.x("create or replace temp table t_fil (y VARCHAR)")
    db.insert_rows("t_fil", sorted((y,) for y in fil))
    filled = {}
    for name, data in (("FLO_IRE", flo), ("BND_IRE_IPRIC", ipric)):
        db.declare(name, "par", ["R", "ALLYEAR", "P", "C", "S", "IE"])
        db.clear(name)
        db.x("create or replace temp table t_fc (r VARCHAR, y VARCHAR, p VARCHAR, c VARCHAR, s VARCHAR, ie VARCHAR, value DOUBLE)")
        db.insert_rows("t_fc", sorted(x + (v,) for x, v in data.items()))
        db.put(name, "select r, y, p, c, s, ie, value from t_fc", zero="eps")
        fillcost(db, name, None, "select y from t_fil")
        filled[name] = {tuple(r[:6]): r[6] for r in db.q(f'select r, y, p, c, s, ie, value from "{name}"')}
        db.clear(name)
    flo = filled["FLO_IRE"]
    # --- LOOP(IE$CARD(FIL),TRACKPC(R,P,C)$((RPC_AIRE(R,P,C)+PRC_VINT(R,P))$RPC_IREIN(R,P,C,IE,'IN')) = YES);
    vint = set(db.q("select r, p from PRC_VINT")) if "PRC_VINT" in db.sym else set()
    trackpc = {(r, p, c) for (r, p, c, ie) in inn if (r, p, c) in aire or (r, p) in vint}
    # --- %VAR%_IRE.FX(RTP_VINTYR(R,FIL(T),T,P),C,TS,IE%SWD%)$(((NOT TRACKPC(R,P,C))*RPCS_VAR(R,P,C,TS))$RPC_IREIN(R,P,C,IE,'IN')) =
    #        EPS+FLO_IRE(R,T,P,C,TS,IE);
    vt = set(db.q("select r, y, p from RTP_VINTYR where y = y2"))
    for (r, p, c, ie) in sorted(inn):
        if (r, p, c) in trackpc:
            continue
        for t in T:
            if t in fil and (r, t, p) in vt:
                for s in rpcs.get((r, p, c), ()):
                    fix.append((r, t, t, p, c, s, ie, flo.get((r, t, p, c, s, ie), 0.0)))
    # --- LOOP(IE,TRACKPC(R,P,C)$((NOT RPC_IREIN(R,P,C,IE,'IN'))$RPC_IRE(R,P,C,IE)) = NO);
    rpcire = set(db.q("select r, p, c, ie from RPC_IRE"))
    trackpc = {x for x in trackpc if not any(x + (ie,) not in inn and x + (ie,) in rpcire for ie in ("IMP", "EXP"))}
    # --- FLO_BND(R,FIL(T),P,C,TS,'FX')$((RPC_AIRE(R,P,C)*RTPCS_VARF(R,T,P,C,TS))$TRACKPC(R,P,C)) =
    #        EPS+SUM(RPC_IREIN(R,P,C,IE,'IN'),FLO_IRE(R,T,P,C,TS,IE));
    for r, t, p, c, s in db.q("select r, y, p, c, s from RTPCS_VARF"):
        if t in fil and (r, p, c) in trackpc and (r, p, c) in aire:
            flo_bnd[(r, t, p, c, s)] = sum(flo.get((r, t, p, c, s, ie), 0.0) for ie in ("IMP", "EXP") if (r, p, c, ie) in inn)
    # --- OPTION CLEAR=TRACKPC,CLEAR=FLO_IRE;
    return filled["BND_IRE_IPRIC"]


def fix_ire(db: DB):
    """bnd_ire.vda 14-15 and 29-30, %VAR%_IRE.FX: the flows of the earlier run (bnd_ire) as bounds of VAR_IRE, after
    the bounds of mod_vars.mod (eqmain.mod 23 includes equ_ext.vda DECLR, which includes bnd_ire.vda) and before those
    of bndmain.mod.  A later .FX of the same column replaces an earlier one."""
    fix = getattr(db, "trade_fix", None)
    if not fix:
        return
    last = {}
    for r in fix:
        last[r[:7]] = r[7]
    cols = ", ".join(f"d{i} VARCHAR" for i in range(7))
    db.x(f'create table if not exists "B_VAR_IRE" ({cols}, lower DOUBLE, upper DOUBLE)')
    db.x(f"create or replace temp table t_irefx ({cols}, value DOUBLE)")
    db.insert_rows("t_irefx", sorted(x + (v,) for x, v in last.items()))
    on = " and ".join(f"b.d{i}=f.d{i}" for i in range(7))
    db.x(f'delete from "B_VAR_IRE" b where exists(select 1 from t_irefx f where {on})')
    db.x('insert into "B_VAR_IRE" select d0, d1, d2, d3, d4, d5, d6, value, value from t_irefx')
    db.bounds.add("VAR_IRE")
