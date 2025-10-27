#!/bin/bash

echo "Capella2FT v0.1"

PATH=/opt/homebrew/bin:$PATH

cd /Users/m.a.ntagengerwa/repos/Capella2FT || exit
source ./.venv/bin/activate
python programs/capella2ft.py "$@" > /dev/null 2>&1

# call query solver
cd /Users/m.a.ntagengerwa/Downloads/bfl-qsat-implementation-with-experiments-main || exit
source ./.venv/bin/activate
cd ./src || exit

find /Users/m.a.ntagengerwa/repos/Capella2FT/out/ -type f -name "*.bfl" -print0 | while IFS= read -r -d '' file; do
    python run_bfl.py "$file"
done

echo "Done!"
