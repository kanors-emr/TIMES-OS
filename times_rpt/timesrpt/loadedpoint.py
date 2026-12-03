# SPDX-License-Identifier: GPL-3.0-or-later
"""The loaded solution point under the solution of a run with FIXBOH.

    python loadedpoint.py <solution.db3> <the file of the loaded point> <model.db3 or model_parquet>

A run with FIXBOH loads the levels and marginals of an earlier run before its solve (spoint.mod 43-47,
execute_loadpoint), fixes the periods up to FIXBOH at them and solves the rest (solve.stp).  The solve replaces the
levels and marginals of the variables and equations of the model; every other record keeps what was loaded: the
equations of the fixed periods, which are not generated, and the variables that are in none of the generated
equations.  The reports and the solution point written after the solve (rptmain.mod, spoint.mod 14-18) read both,
so the fixed periods are reported from the loaded point.

under() does the same for a solution of this implementation: the records of the loaded point that the solution does
not have are added to solution.db3 (level and marginal; no bounds).  The solution holds every column and row of the
model, so a record it does not have is one the model does not have.  Labels are compared without case.

What TIMES clears of the loaded point is cleared in the records added (RT_PP: the periods of a region after its
REG_FIXT, the window; NO_RT: its fixed periods):

    clearsol.stp 9-25 (before the solve)   the levels in the window:
        %VAR%_ACT.L(RVT,P,S) = 0;  _FLO, _IRE, _SIN, _SOUT, _SCAP, _BSPRS alike   (RVT(R,VNT(V,T))$RT_PP(R,T))
        %VAR%_NCAP.L(RT_PP,P) = 0;  %VAR%_COMNET.L(RT_PP,C,S) = 0;  %VAR%_COMPRD.L(RT_PP,C,S) = 0;
        %VAR%_UCT.L(UC_N,T(FIL)) = 0;  %VAR%_UCTS.L(UC_N,T(FIL),S) = 0;       (FIL: the periods fixed in no region)
        %VAR%_UCRT.L(UC_N,RT_PP) = 0;  %VAR%_UCRTS.L(UC_N,RT_PP,S) = 0;  %EQ%G_COMBAL.L(RT_PP,C,S) = 0;
    solve.stp 61                           VAR_ACT.M(RVT,P,S)=0;
    solve.stp 326-329 (after the solve)    the marginals in the fixed periods:
        %VAR%_NCAP.M(R,T,P)$NO_RT(R,T) = 0;  %VAR%_ACT.M(R,V,T,P,S)$NO_RT(R,T) = 0;
        %VAR%_FLO.M(R,V,T,P,C,S)$NO_RT(R,T) = 0;  %VAR%_IRE.M(R,V,T,P,C,S,IE)$NO_RT(R,T) = 0;

A record left with neither level nor marginal is not added.
"""
import os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "times_pp"))

from timespp import refpoint  # noqa: E402

MARK = "__loaded_point"
# symbol: (position of the region, position of the period) in its key; None: no region (FIL)
LEVEL_WINDOW = {"VAR_ACT": (0, 2), "VAR_FLO": (0, 2), "VAR_IRE": (0, 2), "VAR_SIN": (0, 2), "VAR_SOUT": (0, 2),
                "VAR_SCAP": (0, 2), "VAR_BSPRS": (0, 2), "VAR_NCAP": (0, 1), "VAR_COMNET": (0, 1), "VAR_COMPRD": (0, 1),
                "VAR_UCT": (None, 1), "VAR_UCTS": (None, 1), "VAR_UCRT": (1, 2), "VAR_UCRTS": (1, 2), "EQG_COMBAL": (0, 1)}
MARGINAL_FIXED = {"VAR_NCAP": (0, 1), "VAR_ACT": (0, 2), "VAR_FLO": (0, 2), "VAR_IRE": (0, 2)}


def fixed_periods(model):
    """NO_RT of the step of a run with FIXBOH: {(region, period)}, labels in upper case.  model: model.db3, or the
    folder model_parquet (the tables of the step are then in model_steps.db3 beside it)."""
    f = os.path.join(os.path.dirname(os.path.abspath(model)), "model_steps.db3") if os.path.isdir(model) else model
    con = sqlite3.connect(f)
    try:
        if not con.execute("select 1 from sqlite_master where name = '__step1_NO_RT'").fetchone():
            raise SystemExit(f"{f} has no table __step1_NO_RT: not the model of a run with FIXBOH")
        return {(str(r).upper(), str(t).upper()) for r, t, v in con.execute('select * from "__step1_NO_RT"') if v}
    finally:
        con.close()


def cleared(sym, rows, dim, no_rt):
    """rows (labels..., level, marginal) of a symbol of the loaded point with what TIMES clears set to 0."""
    lw, mf = LEVEL_WINDOW.get(sym), MARGINAL_FIXED.get(sym)
    if lw is None and mf is None:
        return rows
    fixed_t = {t for _, t in no_rt}
    out = []
    for r in rows:
        k = [str(x).upper() for x in r[:dim]]
        lev, mar = r[dim], r[dim + 1]
        if lw is not None:
            window = k[lw[1]] not in fixed_t if lw[0] is None else (k[lw[0]], k[lw[1]]) not in no_rt
            lev = 0.0 if window else lev
        if sym == "VAR_ACT" or (mf is not None and (k[mf[0]], k[mf[1]]) in no_rt):
            mar = 0.0      # (VAR_ACT: in the window by solve.stp 61, in the fixed periods by solve.stp 327)
        if lev or mar:
            out.append(tuple(r[:dim]) + (lev, mar))
    return out


# A run with STAGES (a tradeoff analysis too): solve.stp fixes the variables of every SOW in the fixed periods at the
# loaded levels of the deterministic variables (%VAR% is VAS, %SOW% is ,SOW), solve.stp 200-233:
#     %VAR%_ACT.FX(RTP_VINTYR(R,V,BACKWARD(T),P),S%SOW%)$(PRC_TS(R,P,S)) = VAR_ACT.L(R,V,T,P,S);
#     (and FLO, IRE, SIN, SOUT, UPS, UPT, UDP, COMNET, COMPRD, ELAST, DAM, SCAP, BLND alike)
#     %VAR%_NCAP.FX(R,BACKWARD(T),P%SOW%)$RP(R,P) = MAX(EPS,VAR_NCAP.L(R,T,P));
# and after the solve (325)  %VAR%_NCAP.L(R,T,P%SOW%)$((%VAR%_NCAP.L(R,T,P%SOW%) EQ 0)$%VAR%_NCAP.L(R,T,P%SOW%)) = 0;
# A fixed column the model does not have keeps that level (.FX sets .L), with no marginal; the stochastic report reads
# it (rptmain.stc, VAS_x.L). BACKWARD(T) is NO_RT of the region (solve.stp 199, 113).
# name: (position of the region, position of the period) in the key of VAR_x
STOCH_FIXED = {"VAR_ACT": (0, 2), "VAR_FLO": (0, 2), "VAR_IRE": (0, 2), "VAR_SIN": (0, 2), "VAR_SOUT": (0, 2),
               "VAR_UPS": (0, 2), "VAR_UPT": (0, 2), "VAR_UDP": (0, 2), "VAR_COMNET": (0, 1), "VAR_COMPRD": (0, 1),
               "VAR_ELAST": (0, 1), "VAR_DAM": (0, 1), "VAR_NCAP": (0, 1), "VAR_SCAP": (0, 2), "VAR_BLND": (0, 1)}


# solve.stp 28-33, before the step, with STAGES (%EQ% is ES, %SWT% is ,SW_T(T,SOW): every pair of SW_T, T free there):
#     %EQ%G_COMBAL.M(RTC,S%SWT%) $= EQG_COMBAL.M(RTC,S);
#     %EQ%E_COMBAL.M(RTC,S%SWT%) $= EQE_COMBAL.M(RTC,S);
#     %EQ%_PEAK.M(RTC,S%SWT%)    $= EQ_PEAK.M(RTC,S);
# the rows the solves have are replaced by them; the others keep the loaded marginal (the fixed periods)
STOCH_MARGINALS = {"EQG_COMBAL": "ESG_COMBAL", "EQE_COMBAL": "ESE_COMBAL", "EQ_PEAK": "ES_PEAK"}
# solve.stp 326-329, after the solve:  %VAR%_NCAP.M(R,T,P%SOW%)$NO_RT(R,T) = 0;  (and ACT, FLO, IRE)
STOCH_NO_MARGINAL = {"VAR_NCAP": (0, 1), "VAR_ACT": (0, 2), "VAR_FLO": (0, 2), "VAR_IRE": (0, 2)}


def _model_rows(model, name):
    """The rows of a table of the model (model.db3, or the folder model_parquet); [] when it has none."""
    if os.path.isdir(model):
        f = os.path.join(model, name + ".parquet")
        if not os.path.isfile(f):
            return []
        import duckdb
        con = duckdb.connect()
        try:
            return con.execute(f"select * from read_parquet('{f.replace(chr(92), '/')}')").fetchall()
        finally:
            con.close()
    con = sqlite3.connect(model)
    try:
        if not con.execute("select 1 from sqlite_master where name = ?", [name]).fetchone():
            return []
        return con.execute(f'select * from "{name}"').fetchall()
    finally:
        con.close()


def _stochastic(con, have, loaded, no_rt, model):
    """A run with STAGES (VAS_ tables in the solution; nothing otherwise): the levels of the fixed periods of every SOW
    (STOCH_FIXED) and the loaded marginals of the rows the solves do not have (STOCH_MARGINALS) added; the marginals
    of STOCH_NO_MARGINAL in the fixed periods set to 0."""
    vas = {k: v for k, v in have.items() if k.startswith("VAS_")}
    if not vas:
        return {}
    up = lambda x: str(x).upper()
    sows = sorted({up(r[0]) for r in _model_rows(model, "SOW")})
    if not sows:
        for name, _kind, d in vas.values():
            if d:
                sows = sorted(set(sows) | {up(r[0]) for r in con.execute(f'select distinct "d{d - 1}" from "{name}"')})
    added = {}

    def keys(name, d):
        cols = ", ".join(f'"d{i}"' for i in range(d))
        return {tuple(up(x) for x in r) for r in con.execute(f'select {cols} from "{name}"')}

    for sym, (rp, tp) in STOCH_FIXED.items():
        kind, rows = loaded.get(sym, (None, None))
        target = vas.get("VAS_" + sym[4:])
        if kind != "variable" or not rows or target is None:
            continue
        name, _k, d = target
        dim = len(rows[0]) - 2
        if d != dim + 1:
            continue
        there = keys(name, d)
        new = []
        for r in rows:
            k = tuple(r[:dim])
            if (up(k[rp]), up(k[tp])) not in no_rt:
                continue
            lev = r[dim]
            if not lev:                      # NCAP: MAX(EPS,0) is EPS, which 325 sets to 0; the others: 0
                continue
            for w in sows:
                if tuple(up(x) for x in k) + (w,) not in there:
                    new.append(k + (w, lev, 0.0, lev, lev))
        if new:
            con.executemany(f'insert into "{name}" values ({",".join("?" * (d + 4))})', new)
            added[name] = added.get(name, 0) + len(new)
    sw_t = sorted({(up(r[0]), up(r[1])) for r in _model_rows(model, "SW_T")})
    rtc = {tuple(up(x) for x in r[:3]) for r in _model_rows(model, "RTC")}
    for sym, es in STOCH_MARGINALS.items():
        kind, rows = loaded.get(sym, (None, None))
        if kind != "equation" or not rows or not sw_t:
            continue
        dim = len(rows[0]) - 2
        if es in have:
            name, _k, d = have[es]
            if d != dim + 2:
                continue
            there = keys(name, d)
        else:
            name, d, there = es, dim + 2, set()
            cols = "".join(f'"d{i}" TEXT, ' for i in range(d))
            con.execute(f'create table "{name}" ({cols}level REAL, marginal REAL, lower REAL, upper REAL)')
            con.execute("insert into __symbols values (?,?,?)", (name, "equation", d))
        new = []
        for r in rows:
            k, m = tuple(r[:dim]), r[dim + 1]
            if not m or tuple(up(x) for x in k[:3]) not in rtc:
                continue
            for t, w in sw_t:
                if tuple(up(x) for x in k) + (t, w) not in there:
                    new.append(k + (t, w, 0.0, m, None, None))
        if new:
            con.executemany(f'insert into "{name}" values ({",".join("?" * (d + 4))})', new)
            added[name] = added.get(name, 0) + len(new)
    for sym, (rp, tp) in STOCH_NO_MARGINAL.items():
        target = vas.get("VAS_" + sym[4:])
        if target is None or not target[2]:
            continue
        name = target[0]
        zero = [i for i, a, b in con.execute(f'select rowid, "d{rp}", "d{tp}" from "{name}" where marginal <> 0')
                if (up(a), up(b)) in no_rt]
        con.executemany(f'update "{name}" set marginal = 0 where rowid = ?', [(i,) for i in zero])
    return added


def under(solution, point, model):
    """Add to solution.db3 the records of the results file `point` that it does not have, less what TIMES clears
    (the fixed periods from `model`).  -> {symbol: records added}; {} when it was done before (the mark __loaded_point)."""
    no_rt = fixed_periods(model)
    con = sqlite3.connect(solution)
    try:
        if con.execute("select 1 from sqlite_master where name = ?", [MARK]).fetchone():
            return {}
        have = {n.upper(): (n, k, d) for n, k, d in con.execute("select name, kind, dim from __symbols")}
        added = {}
        loaded = refpoint.read(point)
        for sym, (kind, rows) in sorted(loaded.items()):
            if kind not in ("variable", "equation") or not rows:
                continue
            dim = len(rows[0]) - 2
            name = sym
            if sym in have:
                name, _, d = have[sym]
                empty = con.execute(f'select 1 from "{name}" limit 1').fetchone() is None
                if d != dim and empty:              # (a symbol without records is written without index columns)
                    con.execute(f'drop table "{name}"')
                    con.execute("delete from __symbols where name = ?", [name])
                    del have[sym]
                elif d != dim:
                    continue                        # another symbol of the same name: not this model's
            if sym not in have:
                cols = "".join(f'"d{i}" TEXT, ' for i in range(dim))
                con.execute(f'create table "{name}" ({cols}level REAL, marginal REAL, lower REAL, upper REAL)')
                con.execute("insert into __symbols values (?,?,?)", (name, kind, dim))
                there = set()
            else:
                # (upper case by Python, as for the point's labels below: SQLite's upper() leaves letters beyond ASCII)
                sel = ", ".join(f'"d{i}"' for i in range(dim)) or "1"
                there = {tuple(str(x).upper() for x in r) for r in con.execute(f'select {sel} from "{name}"')} if dim else {()}
            new = [r + (None, None) for r in cleared(sym, [r for r in rows if tuple(str(x).upper() for x in r[:dim]) not in there], dim, no_rt)]
            if new:
                con.executemany(f'insert into "{name}" values ({",".join("?" * (dim + 4))})', new)
                added[name] = len(new)
        added.update(_stochastic(con, have, loaded, no_rt, model))
        # the mark: the file, and for each symbol the records added (they are the last rows of its table)
        con.execute(f"create table {MARK} (file TEXT, symbol TEXT, records INTEGER)")
        con.executemany(f"insert into {MARK} values (?,?,?)", [(os.path.abspath(point), n, k) for n, k in added.items()] or
                        [(os.path.abspath(point), None, 0)])
        con.commit()
        return added
    finally:
        con.close()


def main(argv):
    solution, point, model = argv[1:4]
    added = under(solution, point, model)
    print(f"  the loaded point {os.path.basename(point)} under the solution: {sum(added.values()):,} records of "
          f"{len(added)} variables and equations that the model of this run does not have")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
