module.exports = {
  requires: {
    bundle: "ai",
  },
  run: [
    {
      when: "{{!exists('app/run.py')}}",
      method: "shell.run",
      params: {
        message: "git ls-files --deleted -z -- app | git checkout-index -z --stdin"
      }
    },
    {
      method: "shell.run",
      params: {
        venv: "env",
        path: "app",
        message: [
          "uv pip install -r requirements.txt filelock typing-extensions sympy==1.14.0 networkx jinja2 fsspec"
        ]
      }
    },
    {
      method: "script.start",
      params: {
        uri: "torch.js",
        params: {
          venv: "env",
          path: "app",
        }
      }
    },
    {
      method: "shell.run",
      params: {
        venv: "env",
        path: "app",
        message: [
          "python download_models.py && python -c \"import torch, torchvision, onnxruntime, gradio, cv2, insightface; from pathlib import Path; Path('env/.install-complete').touch()\""
        ]
      }
    }
  ]
}