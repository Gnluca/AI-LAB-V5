class AppError(Exception):
	"""Base exception for application errors."""


class ConfigurationError(AppError):
	"""Raised when application configuration is invalid."""


class ServiceError(AppError):
	"""Base exception for service errors."""


class ProviderError(ServiceError):
	"""Raised when a provider operation fails."""


class StorageError(ServiceError):
	"""Raised when a storage operation fails."""