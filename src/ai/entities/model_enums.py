from enum import Enum

class EngineType(Enum):
    """
    Enum to define the different types of LLM engines supported.
    """
    HUGGINGFACE = "huggingface"
    OLLAMA = "ollama"
    GGUF = "gguf"    
    VOICE_ENGINE = "voice_engine" # Voice modeule
    VOICE_INPUT = "voice_input" # Wake word + speech-to-text client (jarvis-wake), for `ai voice`
    VECTOR_MEMORY = "vector_memory" # Long term memory module
    MESH_3D = "mesh3d" # 3D mesh generation module (Hunyuan3D isolated venv)
    GEMINI_API = "gemini_api" # Google Gemini API
    GEMINI_VERTEX = "gemini_vertex" # Google Gemini Vertex AI
    SERVER = "server_hub" # Long term memory module
    CLIENT = "client_link" # Long term memory module
    

class ModelType(Enum):
    """
    Defines the architectural types of language models supported by the application.
    """
    CAUSAL_LM = "causal_lm"       # Models like GPT, Llama (decoder-only)
    SEQ2SEQ_LM = "seq2seq_lm"     # Models like T5, BART (encoder-decoder)
    OLLAMA = "ollama"             # Models served via Ollama
    GGUF = "gguf"                 # GGUF quantized models (typically run with llama.cpp bindings)
    GEMINI = "gemini"             # Gemini Model (Google hosted)
    OPEN_AI = "openai"            # Chat GPT Model (Open AI hosted)
    JARVIS = "jarvis"             # JARVIS Model (Custom implementation with FastAPI backend)
    SD_CPP = "sd_cpp"             # Image model run by stable-diffusion.cpp (server image generation)

    def __str__(self):
        """
        Returns the string representation of the ModelType enum member.
        """
        return self.value

    def __repr__(self):
        """
        Returns the name representation of the ModelType enum member.
        """
        return self.name

class InferenceBackend(Enum):
    """
    Defines the hardware or computational backend used for model inference.
    """
    GPU_CUDA = "cuda"
    GPU_AMD = "amd"
    CPU = "cpu"