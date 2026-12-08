from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title='Financial reports', layout='wide')
st.title('Financial transaction reports')
st.caption('Synthetic data · amounts shown by currency · exported warehouse reports')
folder = Path('output')


def read(name):
    frame = pd.read_csv(folder / f'{name}.csv')
    frame.columns = frame.columns.str.lower()
    return frame


try:
    monthly = read('monthly')
    batches = read('batches')
    reconciliation = read('reconciliation')
    rejects = read('rejects')
except (FileNotFoundError, pd.errors.EmptyDataError):
    st.info('Export the reports first: python -m finance export output')
    st.stop()

if monthly.empty:
    st.info('No accepted transactions to display.')
else:
    code = st.selectbox('Currency', sorted(monthly.currency_code.unique()))
    selected = monthly[monthly.currency_code == code].copy()
    credit = selected.credit_cents.sum() / 100
    debit = selected.debit_cents.sum() / 100
    left, middle, right = st.columns(3)
    left.metric('Credits', f'{credit:,.2f} {code}')
    middle.metric('Debits', f'{debit:,.2f} {code}')
    right.metric('Net movement', f'{credit - debit:,.2f} {code}')
    chart = selected.set_index('report_month')[['credit_cents', 'debit_cents']] / 100
    chart.columns = ['Credits', 'Debits']
    st.bar_chart(chart)

st.subheader('Batch checks')
st.dataframe(batches, hide_index=True)
st.subheader('Amount reconciliation (cents)')
st.dataframe(reconciliation, hide_index=True)
st.subheader('Rejected records')
st.dataframe(rejects, hide_index=True)
