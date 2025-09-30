#!/bin/bash

echo "Capella2FT v0.1"

PATH=/opt/homebrew/bin:$PATH
echo $PATH
cd /Users/m.a.ntagengerwa/repos/Capella2FT || exit
source ./.venv/bin/activate
python main.py "$@"

# tie together Galileo and Query file

# call query solver
cd /Users/m.a.ntagengerwa/Downloads/bfl-qsat-implementation-with-experiments-main || exit
source ./.venv/bin/activate
cd ./src || exit
python run_bfl.py /my/bfl/file

echo "Done!"
