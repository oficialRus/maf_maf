from __future__ import annotations

"""
Audio buffers for voice pipeline.

Реализует два типа буферов согласно for_voice_robot.md:
1. Pre-roll buffer: хранит последние 300-500ms аудио для capture начала фразы
2. Utterance buffer: хранит текущую пользовательскую реплику
"""

from collections import deque
from typing import List


class AudioBuffer:
    def __init__(
        self,
        pre_roll_ms: int = 500,  # 500ms pre-roll
        sample_rate: int = 48000,
        max_utterance_duration_ms: int = 30000,  # 30 sec max utterance
    ) -> None:
        self.sample_rate = sample_rate
        self.pre_roll_samples = int(pre_roll_ms * sample_rate / 1000)
        self.max_utterance_samples = int(max_utterance_duration_ms * sample_rate / 1000)
        
        # Pre-roll: циклический буфер последних N сэмплов
        self.pre_roll: deque[bytes] = deque(maxlen=self.pre_roll_samples)
        
        # Utterance: накопительный буфер текущей реплики
        self.utterance: List[bytes] = []
        
        # Tracking для silence detection
        self.silence_ms = 0
        self.total_utterance_samples = 0
    
    def add_to_preroll(self, pcm_chunk: bytes) -> None:
        """
        Добавить аудиочанк в pre-roll буфер.
        Автоматически выбрасывает старые данные при переполнении.
        """
        # pcm_chunk это bytes с Float32 samples
        samples_count = len(pcm_chunk) // 4  # Float32 = 4 bytes per sample
        
        # Если чанк больше буфера, берём только последние samples
        if samples_count >= self.pre_roll_samples:
            # Берём только последние pre_roll_samples
            start_offset = (samples_count - self.pre_roll_samples) * 4
            self.pre_roll.clear()
            self.pre_roll.append(pcm_chunk[start_offset:])
        else:
            self.pre_roll.append(pcm_chunk)
    
    def add_to_utterance(self, pcm_chunk: bytes) -> None:
        """
        Добавить аудиочанк в utterance буфер.
        Проверяет лимиты и обрезает при необходимости.
        """
        samples_count = len(pcm_chunk) // 4
        
        # Проверяем лимит
        if self.total_utterance_samples + samples_count > self.max_utterance_samples:
            # Обрезаем чанк или игнорируем
            available_samples = max(0, self.max_utterance_samples - self.total_utterance_samples)
            if available_samples > 0:
                self.utterance.append(pcm_chunk[:available_samples * 4])
                self.total_utterance_samples += available_samples
            return
        
        self.utterance.append(pcm_chunk)
        self.total_utterance_samples += samples_count
    
    def move_preroll_to_utterance(self) -> None:
        """
        Переместить весь pre-roll в utterance (вызывается при speech.started).
        """
        for chunk in self.pre_roll:
            self.add_to_utterance(chunk)
        self.pre_roll.clear()
    
    def get_utterance_bytes(self) -> bytes:
        """
        Получить все utterance как один bytes объект.
        """
        return b"".join(self.utterance)
    
    def clear_utterance(self) -> None:
        """
        Очистить utterance буфер.
        """
        self.utterance.clear()
        self.total_utterance_samples = 0
        self.silence_ms = 0
    
    def get_utterance_duration_ms(self) -> int:
        """
        Получить длительность текущего utterance в миллисекундах.
        """
        if self.total_utterance_samples == 0:
            return 0
        return int(self.total_utterance_samples * 1000 / self.sample_rate)