"""Periodieke, passieve ééncompartimentlong met drukgestuurde ademhaling."""
import math

DEFAULT_LUNG = {"compliance": 1.0, "resistance": 200.0, "leak": 0.0}


def simulate(values, settings, mode, vent):
    """Bereken stationaire cyclus; C ml/mbar, R mbar/(l/s), lek l/min/mbar."""
    params = {key: float(settings[key]) for key in DEFAULT_LUNG}
    for key, low, high in [("compliance", .01, 100), ("resistance", 1, 1000), ("leak", 0, 1)]:
        if not math.isfinite(params[key]) or not low <= params[key] <= high:
            raise ValueError("Ongeldige longparameter: " + key)
    measured = {key: None for key in ("PIP", "PEEP", "Pmean", "Pplat", "TVin", "TVex", "MVin", "MVexp", "RRaw", "InsTi", "ExpTi")}
    measured["FIO_2"] = values.get("sFIO_2")
    supported = mode in ("CMV", "SIMV", "SIMV+", "ACV", "ACV+", "CPAP") and vent not in ("VC",)
    if not supported:
        return params, measured, {"samples": [], "period": 1, "note": "Geen passief model voor deze modus/ventilatievorm."}
    peep, peak = values.get("sPEEP"), values.get("sPIP")
    rr, ti = values.get("sRRaw"), values.get("sInsTi")
    if peep is None or (mode != "CPAP" and any(v is None for v in (peak, rr, ti))):
        return params, measured, {"samples": [], "period": 1, "note": "Vul PEEP, Pinsp, frequentie en Tinsp in."}
    cpap = mode == "CPAP"
    period = 1 if cpap else 60 / rr if rr > 0 else 0
    if not cpap and (period <= 0 or ti <= 0 or ti >= period or peak < peep):
        raise ValueError("Longmodel: frequentie > 0, 0 < Tinsp < 60/frequentie en Pinsp ≥ PEEP vereist.")
    te = period - ti if not cpap else 0
    c, resistance = params["compliance"] / 1000, params["resistance"]
    tau = resistance * c
    delta = 0 if cpap else peak - peep
    a = math.exp(-ti / tau) if not cpap else 0
    b = math.exp(-te / tau) if not cpap else 0
    vmax = c * delta * (1 - a) / (1 - a * b) if not cpap else 0
    neonatal = params == DEFAULT_LUNG
    if neonatal and max(0, c * peep + vmax) * 1000 > 50:
        raise ValueError("EasyLung Neonatal: berekend totaalvolume boven 50 ml; verlaag de druk. Het eindstopgedrag is niet gemodelleerd.")
    vmin = vmax * b
    samples = []
    for i in range(601):
        t = period * i / 600
        inspiration = not cpap and t < ti
        pressure = peak if inspiration else peep
        volume = c * delta + (vmin - c * delta) * math.exp(-t / tau) if inspiration else vmax * math.exp(-(t - ti) / tau) if not cpap else 0
        flow = ((pressure - peep) - volume / c) / resistance * 60
        samples.append([pressure, flow + params["leak"] * max(0, pressure), volume * 1000])
    vt = (vmax - vmin) * 1000
    # Flow bij de ventilator is longflow plus parallelle lekflow. Tijdens
    # expiratie komt alleen de negatieve nettoflow terug bij de ventilator.
    leak_rate = params["leak"] * max(0, peep) / 60
    duration = te if leak_rate == 0 else max(0, min(te, tau * math.log(vmax / (tau * leak_rate)))) if vmax > 0 else 0
    expired = max(0, (vmax * (1 - math.exp(-duration / tau)) - leak_rate * duration) * 1000)
    inspired = 0 if cpap else expired + params["leak"] * (max(0, peak) * ti + max(0, peep) * te) / 60 * 1000
    measured.update(PIP=peep if cpap else peak, PEEP=peep,
                    Pmean=peep if cpap else peep + delta * ti / period,
                    Pplat=peep + vmax / c, TVin=inspired, TVex=expired,
                    MVin=0 if cpap else inspired * rr / 1000,
                    MVexp=0 if cpap else expired * rr / 1000,
                    RRaw=0 if cpap else rr, InsTi=None if cpap else ti,
                    ExpTi=None if cpap else te)
    return params, measured, {"samples": samples, "period": period,
        "note": ("EasyLung Neonatal · C 1 ml/mbar · R 200 mbar/(l/s) · 0–50 ml" if neonatal else "Passieve long · aangepaste parameters") + " · geen spontane ademhaling" + (" · CPAP: geen teugvolume" if cpap else "")}
