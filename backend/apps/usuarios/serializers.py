from datetime import timedelta
from math import ceil
from django.conf import settings
from django.contrib.auth import password_validation
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from apps.articulos.models import Articulo
from .models import Usuario, ROLES
from .services import verificar_captcha



class UsuarioSerializer(serializers.ModelSerializer): # Serializer para el modelo de usuario personalizado, que se utilizará para serializar y deserializar los datos del usuario en las vistas de la API
    password = serializers.CharField(write_only=True, required=False) # Campo de contraseña que no se mostrará al serializar el objeto, pero se requerirá al crear o actualizar un usuario
    especialidades = serializers.ListField(
        child=serializers.ChoiceField(choices=Articulo.LineaTematica.choices),
        required=False,
        allow_empty=True,
    )

    class Meta:
        model = Usuario
        fields = [
            'id', 'correo', 'password', 'nombres', 'apellidos', 'telefono',
            'es_administrador', 'es_comite', 'es_autor', 'especialidades',
            'correo_verificado', 'activo', 'last_login', 'creado', 'actualizado',
        ]
        read_only_fields = ['correo_verificado', 'last_login', 'creado', 'actualizado'] # Campos que no se podrán modificar al crear o actualizar un usuario

    def validate_password(self, value): # Validación de la contraseña utilizando las reglas de validación de Django
        password_validation.validate_password(value)
        return value

    def validate(self, attrs): # Validación de los roles del usuario y de la contraseña al crear o actualizar un usuario
        roles = [
            attrs.get('es_administrador', getattr(self.instance, 'es_administrador', False)), # attrs.get() obtiene el valor del atributo si está presente en los datos de entrada, o utiliza getattr() para obtener el valor del atributo del objeto de instancia si no está presente en los datos de entrada. Si el objeto de instancia es None (es decir, se está creando un nuevo usuario), se utiliza False como valor predeterminado.
            attrs.get('es_comite', getattr(self.instance, 'es_comite', False)),
            attrs.get('es_autor', getattr(self.instance, 'es_autor', False)),
        ] # Es una lista de booleanos [False, False, True], simplemente es un autor y ya
        if not any(roles):
            raise serializers.ValidationError('El usuario debe tener al menos un rol.')
        if attrs.get('es_administrador'):
            otros_administradores = Usuario.objects.filter(es_administrador=True)
            if self.instance:
                otros_administradores = otros_administradores.exclude(pk=self.instance.pk)
            if otros_administradores.exists():
                raise serializers.ValidationError('Ya existe un administrador del sistema.')
        if self.instance and self.instance.es_administrador:
            if attrs.get('es_administrador') is False or attrs.get('activo') is False:
                raise serializers.ValidationError('El administrador del sistema debe conservar su rol y seguir activo.')
        if self.instance is None and not attrs.get('password'): # Si se está creando un nuevo usuario (self.instance es None) y no se proporciona una contraseña en los datos de entrada (attrs.get('password') es None), se lanza una excepción de validación indicando que la contraseña es obligatoria.
            raise serializers.ValidationError({'password': 'La contraseña es obligatoria.'})

        # Las especialidades solo tienen sentido para miembros del comite cientifico.
        es_comite = attrs.get('es_comite', getattr(self.instance, 'es_comite', False))
        especialidades = attrs.get('especialidades', getattr(self.instance, 'especialidades', []))
        if especialidades and not es_comite:
            raise serializers.ValidationError({
                'especialidades': 'Solo un miembro del comite puede tener especialidades.',
            })
        if len(set(especialidades)) != len(especialidades):
            raise serializers.ValidationError({
                'especialidades': 'No se puede repetir una linea tematica.',
            })
        return attrs

    # Se sobreescribe la conttraseña para lograr encriptarla y no guardarla en texto plano, además de poder actualizarla
    def create(self, validated_data): # Como se guarda un usuario nuevo
        password = validated_data.pop('password') # Saca la contraseña del diccionario validated_data para que no se guarde en texto plano en la base de datos
        return Usuario.objects.create_user(password=password, **validated_data)

    # Esta seria la forma de actualizar un usuario
    def update(self, instance, validated_data):
        password = validated_data.pop('password', None) # Saca la contraseña del diccionario si vino sino se deja en None
        usuario = super().update(instance, validated_data) # Super deja que se actualicen los demás campos del usuario, y luego se actualiza la contraseña si vino en los datos de entrada
        if password: # Solo si se envio una contraseña nueva se encripta y se guarda
            usuario.set_password(password)
            usuario.save()
        return usuario




# Esta clase seria para lo que usa un usuario normal en nuestro caso seria autor
class DatosPersonalesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuario
        fields = ['id', 'correo', 'nombres', 'apellidos', 'telefono', 'es_administrador', 'es_comite', 'es_autor', 'especialidades']
        read_only_fields = ['id', 'correo', 'es_administrador', 'es_comite', 'es_autor', 'especialidades']




# Para cuando los usuarios autores se registran de manera
class RegistroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    captcha = serializers.CharField(write_only=True)

    class Meta:
        model = Usuario
        fields = ['id', 'correo', 'password', 'nombres', 'apellidos', 'telefono', 'captcha'] # No incluye roles, ni tampoco activo si alguien los envia pues simplemente los ignora
        read_only_fields = ['id']

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    def validate_captcha(self, value):
        request = self.context.get('request')
        ip = request.META.get('REMOTE_ADDR') if request else None
        if not verificar_captcha(value, ip): # Reutiliza verificar_captcha de services
            raise serializers.ValidationError('La verificación CAPTCHA no es válida.')
        return value

    def create(self, validated_data):
        validated_data.pop('captcha') # Antes de crear el usuario saca el captcha porque no pertenece al usuario
        password = validated_data.pop('password') # Saca la contraseña para no devolverla
        return Usuario.objects.create_user(password=password, es_autor=True, **validated_data) # Crea el usuario como autor de manera fija








class LoginSerializer(TokenObtainPairSerializer): # Heredamos el token para añadirle nuevas validaciones
    captcha = serializers.CharField(write_only=True) # Captcha como nuevo campos obligatorio


    @classmethod # Sirve para agregarle el dato rol_activo
    def get_token(cls, user):
        token = super().get_token(user)
        token['rol_activo'] = user.rol_inicial
        return token
    def validate(self, attrs):
        request = self.context.get('request')
        ip = request.META.get('REMOTE_ADDR') if request else None
        if not verificar_captcha(attrs['captcha'], ip):
            raise serializers.ValidationError({'captcha': 'La verificación CAPTCHA no es válida.'})

        usuario = Usuario.objects.filter(correo=attrs['correo']).first()
        ahora = timezone.now()

        # Revisa si la cuenta no esta bloqueada o que
        if usuario and usuario.bloqueado_hasta and usuario.bloqueado_hasta > ahora:
            minutos = ceil((usuario.bloqueado_hasta - ahora).total_seconds() / 60)
            raise AuthenticationFailed(
                f'Cuenta bloqueada por demasiados intentos fallidos. Intenta de nuevo en {minutos} minuto(s).'
            )

        try:
            datos = super().validate(attrs) # Revisa el correo y la contraseña para generar los tokens
        except AuthenticationFailed:
            if usuario:
                usuario.intentos_fallidos += 1
                if usuario.intentos_fallidos >= settings.LOGIN_MAX_INTENTOS:
                    usuario.bloqueado_hasta = ahora + timedelta(minutes=settings.LOGIN_MINUTOS_BLOQUEO)
                    usuario.intentos_fallidos = 0
                usuario.save(update_fields=['intentos_fallidos', 'bloqueado_hasta'])
            raise

        if self.user.intentos_fallidos or self.user.bloqueado_hasta:
            self.user.intentos_fallidos = 0
            self.user.bloqueado_hasta = None
            self.user.save(update_fields=['intentos_fallidos', 'bloqueado_hasta'])

        # Asi la respuesta del login incluye los roles y el rol activo y el front sabe si debe mostrar la pantalla para elegir el rol
        datos['roles'] = self.user.roles
        datos['rol_activo'] = self.user.rol_inicial
        return datos


# Valida lo que lleva al elegir el rol
class SeleccionarRolSerializer(serializers.Serializer):
    rol = serializers.ChoiceField(choices=ROLES) # Solo acepta administrador, comite o autor

    # HU-94: el refresh de la sesion anterior, para invalidarlo al cambiar de rol
    refresh = serializers.CharField(required=False, write_only=True)

    def validate_rol(self, value): # Verifica que el usuario tenga ese rol
        if value not in self.context['request'].user.roles:
            raise serializers.ValidationError('No tienes este rol.')
        return value

    def validate_refresh(self, value):
        try:
            token = RefreshToken(value)
        except TokenError:
            raise serializers.ValidationError('La sesión anterior no es válida o ya expiró.')
        if str(token.get('user_id')) != str(self.context['request'].user.pk):
            raise serializers.ValidationError('La sesión anterior no pertenece a este usuario.')
        return token

# Solo sirve para que swagger documente la forma de la respuesta del login y de la seleccion del rol
class SesionSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    access = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())
    rol_activo = serializers.CharField(allow_null=True)



# Recibe el correo para solicitar el codigo de recuperacion
class SolicitarCodigoSerializer(serializers.Serializer):
    correo = serializers.EmailField()




# Recibe el correo, el codigo de 6 digitos y la contraseña nueva
class RestablecerContrasenaSerializer(serializers.Serializer):
    correo = serializers.EmailField()
    codigo = serializers.RegexField(r'^\d{6}$', error_messages={'invalid': 'El código debe tener 6 dígitos.'})
    password = serializers.CharField(write_only=True)

    def validate_password(self, value):
        password_validation.validate_password(value)  # Mismas reglas de seguridad que el registro
        return value
