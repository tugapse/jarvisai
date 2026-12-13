import os
# Triton 3.9 warns (mid-answer, from the TTS thread) when this is unset; 1 keeps today's behaviour.
os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")
import torch
import copy
import numpy as np
from ai.modules.voice.base_module import BaseVoiceModule
import ai.functions as func
from ai.core.hf_cache import find_local_snapshot, load_pretrained, offline_forced, resolve_model

class VibeVoiceModule(BaseVoiceModule):
    """
    VibeVoiceVoiceModule implements the VibeVoice-Realtime-0.5B text-to-speech model.

    This module automatically detects the available hardware (CUDA or CPU) and utilizes
    the official Microsoft VibeVoice package for high-quality, real-time audio generation.
    It handles loading voice embeddings from specified local files.
    """
    def __init__(self, model_id="microsoft/VibeVoice-Realtime-0.5B", voice_file="pt-Spk1_man", volume=1.0, **kwargs):
        """
        Initializes the VibeVoice module.

        Args:
            model_id (str): The identifier for the VibeVoice model to load.
            voice_file (str): The name of the voice profile file (e.g., "pt-Spk1_man").
            volume (float): The playback volume multiplier.
            **kwargs: Additional keyword arguments passed to the BaseVoiceModule.
        """
        # Initialize the base class (starts audio queues and playback threads)
        super().__init__(sample_rate=24000, volume=volume, **kwargs)
        
        self.model_id = model_id
        self.voice_file = voice_file
        
        # Runtime hardware state
        self.model = None
        self.processor = None
        self.voice_embeddings = None
        self.device = None
        self.model_dtype = None

    def preload(self):
        """
        Triggers the actual model loading sequence.

        This method is called by the ModuleRegistry to prepare the module for use.
        """
        func.log("VibeVoice: Preloading model components...")
        self._initialize_model()

    def _initialize_model(self):
        """
        Auto-detects hardware and loads the VibeVoice weights using the local package.

        This method handles device selection, voice file path discovery, loading voice
        embeddings, and loading the core model and processor components.
        """
        from vibevoice import VibeVoiceStreamingForConditionalGenerationInference, VibeVoiceStreamingProcessor # type: ignore
        from pathlib import Path
        
        # 1. Hardware Detection
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model_dtype = torch.float16 if "cuda" in self.device else torch.float32
        
        func.log(f"VibeVoice: Initializing on {self.device.upper()} ({self.model_dtype})")

        # 2. Path Discovery for Voice Files
        voices_dir = None
        # Search up the directory tree for the 'assets/voices' directory
        p = Path(__file__).resolve()
        for parent in p.parents:
            potential_path = parent / "assets" / "voices"
            if potential_path.is_dir():
                voices_dir = potential_path
                break

        voice_path = None
        if not voices_dir:
            func.log("VibeVoice: WARNING - Could not locate 'assets/voices' directory.", level="WARN")
        else:
            # Ensure the voice file has the correct extension
            if self.voice_file:
                voice_file_name = self.voice_file if self.voice_file.endswith('.pt') else f"{self.voice_file}.pt"
                potential_voice_path = voices_dir / voice_file_name
            else:
                voice_file_name = None
                potential_voice_path = None

            if potential_voice_path and potential_voice_path.is_file():
                voice_path = potential_voice_path
            else:
                # Fallback to first available voice if preferred one is missing
                func.log(f"VibeVoice: Preferred voice '{voice_file_name}' not found, searching for another.", level="WARN")
                try:
                    voice_path = next(voices_dir.glob('*.pt'))
                    func.log(f"VibeVoice: Falling back to '{voice_path.name}'.", level="INFO")
                except StopIteration:
                    func.log(f"VibeVoice: No '.pt' voice files found in {voices_dir}.", level="WARN")

        # 3. Load Voice Profile
        if voice_path:
            func.log(f"VibeVoice: Loading voice profile: {voice_path.name}")
            raw_embeddings = torch.load(voice_path, map_location=self.device, weights_only=False)
            self.voice_embeddings = self._recursive_cast(raw_embeddings)
        
        # 4. Load Processor
        source = resolve_model(self.model_id)
        self.processor = VibeVoiceStreamingProcessor.from_pretrained(
            source.name_or_path,
            local_files_only=source.local_files_only and (offline_forced() or self._text_tokenizer_cached(source)),
        )
        
        func.log("VibeVoice: Loading model weights (this may take a moment)...")
        
        # 5. Load Model
        self.model = load_pretrained(
            VibeVoiceStreamingForConditionalGenerationInference.from_pretrained,
            self.model_id,
            torch_dtype=self.model_dtype
        ).to(self.device)
        
        if hasattr(self.model, "set_ddpm_inference_steps"):
            self.model.set_ddpm_inference_steps(num_steps=5)
            
        func.log("VibeVoice: Model ready.")


    @staticmethod
    def _text_tokenizer_cached(source):
        """
        The processor also loads a text tokenizer from a separate repo (named in
        preprocessor_config.json); it may only run offline if that repo is cached too.

        Args:
            source: The model source object containing path information.

        Returns:
            bool: True if the tokenizer repository is locally available or if the check passes.
        """
        import json
        from pathlib import Path

        config_path = Path(source.name_or_path) / "preprocessor_config.json"
        try:
            config = json.loads(config_path.read_text())
        except (OSError, ValueError):
            config = {}
        tokenizer_repo = config.get("language_model_pretrained_name") or "Qwen/Qwen2.5-1.5B"
        if Path(tokenizer_repo).expanduser().is_dir():
            return True
        return find_local_snapshot(tokenizer_repo, required_files=("tokenizer_config.json",)) is not None

    def _recursive_cast(self, obj):
        """
        Recursively casts objects (Tensors, dicts, lists, custom objects) to the 
        module's selected device and data type.

        Args:
            obj: The object to cast.

        Returns:
            The casted object.
        """
        if isinstance(obj, torch.Tensor):
            return obj.to(device=self.device, dtype=self.model_dtype if obj.is_floating_point() else None)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                obj[k] = self._recursive_cast(v)
            return obj
        elif isinstance(obj, list):
            for i in range(len(obj)):
                obj[i] = self._recursive_cast(obj[i])
            return obj
        elif hasattr(obj, "__dict__"):
            for k, v in vars(obj).items():
                setattr(obj, k, self._recursive_cast(v))
            return obj
        return obj

    def _run_inference(self, text: str) -> np.ndarray:
        """
        Converts input text into an audio waveform using the loaded VibeVoice model.

        Args:
            text (str): The text string to be synthesized into speech.

        Returns:
            np.ndarray: The generated audio waveform as a NumPy array. Returns an array of zeros if input is invalid.
        """
        if not self.model or not text.strip():
            return np.zeros(1, dtype=np.float32)

        prompt_cache = copy.deepcopy(self.voice_embeddings)
        
        raw_inputs = self.processor.process_input_with_cached_prompt(
            text=text, 
            cached_prompt=prompt_cache, 
            padding=True, 
            return_tensors="pt"
        )
        
        inputs = self._recursive_cast(raw_inputs)
        
        with torch.no_grad():
            autocast_dev = "cuda" if "cuda" in str(self.device) else "cpu"
            with torch.amp.autocast(device_type=autocast_dev, dtype=self.model_dtype):
                output = self.model.generate(
                    **inputs, 
                    tokenizer=self.processor.tokenizer, 
                    cfg_scale=1.5, 
                    all_prefilled_outputs=prompt_cache
                )
        
        if hasattr(output, 'speech_outputs') and output.speech_outputs:
            audio_tensor = torch.cat(output.speech_outputs, dim=-1) if len(output.speech_outputs) > 1 else output.speech_outputs[0]
        else:
            audio_tensor = output.wav if hasattr(output, 'wav') else output.audio
            
        # Convert to numpy and return to BaseVoiceModule for playback
        audio_data = audio_tensor.cpu().numpy().squeeze().astype(np.float32)
        
        # Diagnostic Log
        max_amp = np.max(np.abs(audio_data)) if len(audio_data) > 0 else 0
        func.debug(f"VibeVoice: Audio generated (Peak Amplitude: {max_amp:.4f})", level="DEBUG")
        
        return audio_data