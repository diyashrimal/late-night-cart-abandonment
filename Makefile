PY ?= python

.PHONY: all data analysis experiment dashboard clean

all: data analysis experiment

data:
	cd src && $(PY) generate_data.py

analysis:
	cd src && $(PY) analysis.py

experiment:
	cd src && $(PY) experiment.py

dashboard:
	streamlit run app/streamlit_app.py

clean:
	rm -rf data results assets
