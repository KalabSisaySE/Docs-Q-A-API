from django.urls import path

from apps.chat import views

app_name = "chat"

urlpatterns = [
    path("widget.js", views.widget_js, name="widget_js"),
    path("widget-demo/", views.widget_demo, name="widget_demo"),
    path("kb/<slug:slug>/chat/", views.chat_page, name="chat"),
]
