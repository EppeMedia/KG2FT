import requests
from io import StringIO
import pandas as pd

FDEP_CHAIN_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT ?c1 ?c2 ?f1 ?f2 ?r

WHERE {{
  ?c1 rdf:type :Component.
  ?c2 rdf:type :Component.

  ?c1 :has ?f1.
  ?f1 rdf:type :Production.
  ?f1 :produces ?r.

  ?c2 :has ?f2.
  ?f2 rdf:type :Consumption.
  ?f2 :consumes ?r.
  
  ?r rdf:type :ResourceType.
    
  ?exchange rdf:type :ResourceExchange.
  ?f1 :provides ?exchange.
  ?exchange :item ?r.
  ?f2 :receives ?exchange.

  ?f1 :outputsTo ?f2.
}}
"""

REDUNDANCY_QUERY = f"""
PREFIX : <%1>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?source1 ?source2 ?sink
    ?f1 ?f2 ?f3 ?r

WHERE {{

  %2

  ?source1 rdf:type :Component.
  ?source2 rdf:type :Component.
  ?sink rdf:type :Component.

  ?source1 :has ?f1.
  ?f1 rdf:type :Production.
  ?f1 :produces ?r.
    
  ?source2 :has ?f2.
  ?f2 rdf:type :Production.
  ?f2 :produces ?r.

  ?sink :has ?f3.
  ?f3 rdf:type :Consumption.
  ?f3 :consumes ?r.
  
  ?r rdf:type :ResourceType.
    
  ?exchange1 rdf:type :ResourceExchange.
  ?f1 :provides ?exchange1.
  ?exchange1 :item ?r.
  ?f3 :receives ?exchange1.

  ?f1 :outputsTo ?f3.
    
  ?exchange2 rdf:type :ResourceExchange.
  ?f2 :provides ?exchange2.  
  ?exchange2 :item ?r.
  ?f3 :receives ?exchange2.

  ?f2 :outputsTo ?f3.

  FILTER (?f1 != ?f2).
}}
"""

def fetch_fdep_chains(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = FDEP_CHAIN_QUERY.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?component1 :fromSource "\\"{source}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

def fetch_redundancies(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = REDUNDANCY_QUERY.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?sink :fromSource "\\"{source}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))
