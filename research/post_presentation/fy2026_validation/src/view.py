"""Generate a local exploration view without changing the cohort or any forecast."""
from panel import *
def build(out):
    data=read(out/'sensitivity_predictions.csv')
    source=keyed(out/'case_forecasts.csv','ticker')
    for d in data:
        src=source[d['ticker']]
        d.update(verdict=src['label'],date=src['filed'],vix=src['vix'])
    items={'gate_20':'Original rule, VIX below 20','verdict_only':'Verdict only, VIX below 20','no_own_issuer':'Evidence from other issuers','gate_always':'Always adjust','gate_inverse':'VIX at least 20','gate_16':'VIX below 16','gate_18':'VIX below 18','gate_22':'VIX below 22','gate_24':'VIX below 24','gate_linear':'Continuous VIX weight','no_amount':'Without amount flag','no_adverse':'Without adverse flag','no_financial':'Without financial flag','penalty20':'Ridge penalty 20','penalty240':'Ridge penalty 240','sequential':'Include matured new observations'}
    template=(ROOT/'src/preview.html').read_text()
    (out/'Forecast review.html').write_text(template.replace('/*INSERT*/',json.dumps([items,data]).replace('<','\\u003c')))

