"""
Platforms package — abstraction layer for different job platforms.
"""
from platforms.base import BasePlatform
from platforms.yc import YCPlatform

__all__ = ["BasePlatform", "YCPlatform"]
