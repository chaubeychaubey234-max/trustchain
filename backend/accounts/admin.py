from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, UserProfile


@admin.register(User)
class TrustChainUserAdmin(UserAdmin):
    list_display = ("username", "email", "is_staff", "date_joined")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "ethereum_address", "updated_at")
    search_fields = ("user__username", "display_name", "ethereum_address")
