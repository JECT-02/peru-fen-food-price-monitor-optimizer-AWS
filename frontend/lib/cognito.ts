const REGION = process.env.NEXT_PUBLIC_COGNITO_REGION ?? "us-east-1";
const CLIENT_ID = process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID ?? "";
const CLAVE_SESION = "canasta_sesion_cuenta";

export type SesionCuenta = {
  idToken: string;
  refreshToken: string;
  expiresAt: number;
  email: string;
};

type RespuestaAuth = {
  AuthenticationResult?: {
    IdToken?: string;
    AccessToken?: string;
    RefreshToken?: string;
    ExpiresIn?: number;
  };
  ChallengeName?: string;
};

const MENSAJES_ERROR: Record<string, string> = {
  NotAuthorizedException: "Correo o contrasena incorrectos.",
  UserNotFoundException: "Correo o contrasena incorrectos.",
  UserNotConfirmedException:
    "La cuenta no esta confirmada. Avisa al administrador.",
  PasswordResetRequiredException:
    "La cuenta requiere cambio de contrasena. Avisa al administrador.",
  TooManyRequestsException: "Demasiados intentos. Espera unos minutos.",
  InvalidParameterException: "Revisa el correo y la contrasena.",
};

function decodificarIdToken(token: string): { email?: string } {
  try {
    const partes = token.split(".");
    if (partes.length < 2) {
      return {};
    }
    const base64 = partes[1].replace(/-/g, "+").replace(/_/g, "/");
    const rellenado = base64.padEnd(
      base64.length + ((4 - (base64.length % 4)) % 4),
      "="
    );
    const binario = atob(rellenado);
    const bytes = Uint8Array.from(binario, (caracter) => caracter.charCodeAt(0));
    const texto = new TextDecoder().decode(bytes);
    const datos = JSON.parse(texto);
    return typeof datos === "object" && datos !== null ? datos : {};
  } catch {
    return {};
  }
}

function mensajeError(cuerpo: unknown, respaldo: string): string {
  if (cuerpo && typeof cuerpo === "object") {
    const dato = cuerpo as { __type?: string; message?: string };
    const tipo = (dato.__type ?? "").split("#").pop() ?? "";
    if (MENSAJES_ERROR[tipo]) {
      return MENSAJES_ERROR[tipo];
    }
    if (tipo === "CodeDeliveryFailureException") {
      return "No fue posible enviar el mensaje de verificacion.";
    }
  }
  return respaldo;
}

async function llamarCognito(
  objetivo: string,
  cuerpo: Record<string, unknown>
): Promise<RespuestaAuth> {
  if (!CLIENT_ID) {
    throw new Error("El inicio de sesion no esta configurado.");
  }
  const respuesta = await fetch(
    `https://cognito-idp.${REGION}.amazonaws.com/`,
    {
      method: "POST",
      headers: {
        "content-type": "application/x-amz-json-1.1",
        "x-amz-target": `AWSCognitoIdentityProviderService.${objetivo}`,
      },
      body: JSON.stringify(cuerpo),
    }
  );
  let datos: unknown = null;
  try {
    datos = await respuesta.json();
  } catch {
    datos = null;
  }
  if (!respuesta.ok) {
    throw new Error(
      mensajeError(
        datos,
        "No fue posible conectar con el servicio de cuentas. Intenta de nuevo."
      )
    );
  }
  return (datos ?? {}) as RespuestaAuth;
}

function crearSesion(
  resultado: NonNullable<RespuestaAuth["AuthenticationResult"]>,
  refreshTokenPrevio = ""
): SesionCuenta | null {
  if (!resultado.IdToken) {
    return null;
  }
  const refreshToken = resultado.RefreshToken ?? refreshTokenPrevio;
  if (!refreshToken) {
    return null;
  }
  const payload = decodificarIdToken(resultado.IdToken);
  const duracion = Number(resultado.ExpiresIn ?? 3600);
  return {
    idToken: resultado.IdToken,
    refreshToken,
    expiresAt: Date.now() + duracion * 1000,
    email: payload.email ?? "",
  };
}

export function leerSesion(): SesionCuenta | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const texto = window.sessionStorage.getItem(CLAVE_SESION);
    if (!texto) {
      return null;
    }
    const dato = JSON.parse(texto);
    if (
      !dato ||
      typeof dato !== "object" ||
      typeof dato.idToken !== "string" ||
      typeof dato.refreshToken !== "string" ||
      typeof dato.expiresAt !== "number"
    ) {
      return null;
    }
    return {
      idToken: dato.idToken,
      refreshToken: dato.refreshToken,
      expiresAt: dato.expiresAt,
      email: typeof dato.email === "string" ? dato.email : "",
    };
  } catch {
    return null;
  }
}

export function guardarSesion(sesion: SesionCuenta): void {
  if (typeof window === "undefined") {
    return;
  }
  window.sessionStorage.setItem(CLAVE_SESION, JSON.stringify(sesion));
}

export function borrarSesion(): void {
  if (typeof window === "undefined") {
    return;
  }
  window.sessionStorage.removeItem(CLAVE_SESION);
}

export async function iniciarSesion(
  email: string,
  password: string
): Promise<SesionCuenta> {
  const datos = await llamarCognito("InitiateAuth", {
    AuthFlow: "USER_PASSWORD_AUTH",
    ClientId: CLIENT_ID,
    AuthParameters: {
      USERNAME: email.trim(),
      PASSWORD: password,
    },
  });
  if (datos.ChallengeName === "NEW_PASSWORD_REQUIRED") {
    throw new Error(
      "La cuenta requiere cambio de contrasena. Avisa al administrador."
    );
  }
  const resultado = datos.AuthenticationResult;
  if (!resultado) {
    throw new Error("No fue posible iniciar sesion.");
  }
  const sesion = crearSesion(resultado);
  if (!sesion) {
    throw new Error("No fue posible iniciar sesion.");
  }
  guardarSesion(sesion);
  return sesion;
}

export async function renovarSesion(
  sesion: SesionCuenta
): Promise<SesionCuenta | null> {
  try {
    const datos = await llamarCognito("InitiateAuth", {
      AuthFlow: "REFRESH_TOKEN_AUTH",
      ClientId: CLIENT_ID,
      AuthParameters: {
        REFRESH_TOKEN: sesion.refreshToken,
      },
    });
    const resultado = datos.AuthenticationResult;
    if (!resultado) {
      return null;
    }
    const renovada = crearSesion(resultado, sesion.refreshToken);
    if (!renovada) {
      return null;
    }
    guardarSesion(renovada);
    return renovada;
  } catch {
    return null;
  }
}

export async function sesionVigente(
  sesion: SesionCuenta
): Promise<SesionCuenta | null> {
  if (sesion.expiresAt - 60000 > Date.now()) {
    return sesion;
  }
  return renovarSesion(sesion);
}
