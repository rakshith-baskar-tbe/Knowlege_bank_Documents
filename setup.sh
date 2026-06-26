#!/bin/bash
# Create Python venv and install dependencies for the PDF Knowledge Bank app.

# 1. Create venv
python3.12 -m venv .venv
source .venv/bin/activate

# 2. Upgrade pip
pip install --upgrade pip

# 3. Install shared dependencies
pip install -r requirements.txt

# 4. Install runtime packages that are required by the app but not pinned in requirements.txt
pip install "numpy<2" llama-cpp-python pandas==2.2.1 scikit-learn==1.4.2

# 5. Verify torch CUDA
python -c "import torch; print('CUDA available:', torch.cuda.is_available()); print('Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"

# 6. Verify llama-cpp-python
python -c "import llama_cpp; print('llama-cpp-python import OK')"

echo "Setup complete. Activate with: source .venv/bin/activate"
