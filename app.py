import mysql.connector as ms
import pandas as pd
import streamlit as st

mydb = ms.connect(
    host="localhost",
    user="root",
    password="Rudram@6527",
    database="shiv_enterprice"
)

mycur = mydb.cursor()

query = "select * from items;"

mycur.execute(query)
data = mycur.fetchall()

st.dataframe(pd.DataFrame(data), hide_index=True)
