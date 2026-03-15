from __future__ import annotations

"""
Wake word detection для voice pipeline.

Интерфейс согласно for_voice_robot.md:
- feed(pcm_chunk) -> bool

Для MVP реализуем простой энергетический детектор.
Позже можно заменить на Porcupine, Snowboy или другую библиотеку.
"""

import struct
from typing import List


class WakeWordDetector:
    def __init__(
        self,
        # Делаем детектор значительно менее чувствительным: нужен более громкий и
        # более длительный сигнал, чтобы сработать.
        energy_threshold: float = 0.1,  # Порог энергии для активации
        min_energy_frames: int = 6,      # Минимум подряд кадров выше порога
        sample_rate: int = 48000,
    ) -> None:
        self.energy_threshold = energy_threshold
        self.min_energy_frames = min_energy_frames
        self.sample_rate = sample_rate
        
        # Состояние детектора
        self.energy_frames_count = 0
    
    def feed(self, pcm_chunk: bytes) -> bool:
        """
        Подать очередной аудиочанк в детектор wake word.
        
        Args:
            pcm_chunk: bytes с Float32 LE mono samples
            
        Returns:
            bool: True если wake word детектирован
        """
        
        # Вычисляем энергию (RMS) текущего чанка
        energy = self._calculate_rms_energy(pcm_chunk)
        
        # Отладочное логирование для первых чанков
        if self.energy_frames_count < 5:
            print(f"[wakeword] Energy: {energy:.6f} (threshold: {self.energy_threshold})")
        
        # Проверяем энергию: считаем только достаточно громкие кадры
        if energy >= self.energy_threshold:
            self.energy_frames_count += 1
            if getattr(self, "_debug_count", 0) <= 5:
                print(f"[wakeword] DEBUG: energy >= threshold, count={self.energy_frames_count}")
        else:
            # Сбрасываем счётчик при тишине
            self.energy_frames_count = max(0, self.energy_frames_count - 1)
        
        # Wake word детектирован если достаточно кадров с ненулевой энергией
        if self.energy_frames_count >= self.min_energy_frames:
            # Сбрасываем после детекции  
            self.energy_frames_count = 0
            print(f"[wakeword] Wake word detected! Energy: {energy:.6f}")
            return True
        
        return False
    
    def _calculate_rms_energy(self, pcm_chunk: bytes) -> float:
        """
        Вычислить RMS энергию аудиочанка.
        """
        if len(pcm_chunk) < 4:
            return 0.0
        
        # Декодируем Float32 samples
        samples = []
        for i in range(0, len(pcm_chunk), 4):
            if i + 4 <= len(pcm_chunk):
                sample = struct.unpack("<f", pcm_chunk[i:i+4])[0]
                samples.append(sample)
        
        if not samples:
            return 0.0
        
        # Отладка первых сэмплов
        if len(samples) <= 5 and hasattr(self, '_debug_count'):
            print(f"[wakeword] DEBUG: chunk_len={len(pcm_chunk)}, samples_count={len(samples)}")
            print(f"[wakeword] DEBUG: first_samples={samples[:min(3, len(samples))]}")
        
        # Устанавливаем флаг отладки
        if not hasattr(self, '_debug_count'):
            self._debug_count = 0
        self._debug_count += 1
        
        # RMS = sqrt(mean(x^2))
        sum_squares = sum(sample * sample for sample in samples)
        mean_square = sum_squares / len(samples)
        energy = mean_square ** 0.5
        
        # Если первый раз, показываем детали
        if self._debug_count <= 3:
            print(f"[wakeword] DEBUG #{self._debug_count}: sum_squares={sum_squares:.8f}, mean_square={mean_square:.8f}, energy={energy:.8f}")
        
        return energy
    
    def reset(self) -> None:
        """
        Сбросить состояние детектора (для новой сессии).
        """
        self.energy_frames_count = 0