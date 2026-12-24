from rest_framework import serializers


class WorkspaceCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)


class SubscribeSerializer(serializers.Serializer):
    plan_code = serializers.CharField(max_length=32)
    monitored_seats = serializers.IntegerField(required=False, min_value=1, default=1)
    feature_codes = serializers.ListField(
        child=serializers.CharField(max_length=32),
        required=False,
        default=list,
    )


class QuoteSerializer(SubscribeSerializer):
    pass


class MemberInviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=["admin", "monitor", "viewer"])
