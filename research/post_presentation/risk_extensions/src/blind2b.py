"""Source-only blank independent assessment form. No prices, answers or prior quotes."""
from sections import read,write
from cases2b import inputs
def blank(out):
    registry={r['id']:r for r in read(inputs/'calendar.csv')}
    z=sorted({r['ticker'] for r in registry.values()})
    write(out/'second_reader.csv',[dict(ticker=t,prior=registry[t+'-a']['url'],current=registry[t+'-b']['url'],
        prior_quote='',current_quote='',decision='',driver='',stage='',monetary_amount='',
        prior_occurrence_checked='',ambiguous='',reason='',reviewer_type='',date='') for t in z])
